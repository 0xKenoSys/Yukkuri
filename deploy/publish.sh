#!/usr/bin/env bash
# 把 dist/ 发布成一个静态站: <名字>.$BASE_DOMAIN, 托管在 Cloudflare Pages.
# 建仓库、写 Secrets、建 Pages 项目、绑域名、写 DNS 的做法都沿用 sitegen (newsite.sh),
# 只是不经 Zola: dist/ 原样上传.
#
# 用法:
#   deploy/publish.sh 名字                   第一次: 建站并上线;  之后: 更新 (例: deploy/publish.sh youmu)
#   deploy/publish.sh 名字 -d 完整域名       指定域名 (仅第一次有效)
#   deploy/publish.sh 名字 --public          GitHub 仓库设为公开 (默认私有, 仅第一次有效)
#
# 前置: git, gh (已 gh auth login), 以及 sitegen 的个人配置 ~/.config/sitegen.env
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG_FILE="${SITEGEN_CONFIG:-$HOME/.config/sitegen.env}"
if [ -f "$CONFIG_FILE" ]; then . "$CONFIG_FILE"; fi
: "${GITHUB_USER:?请在 $CONFIG_FILE 中设置 GITHUB_USER}"
: "${BASE_DOMAIN:?请在 $CONFIG_FILE 中设置 BASE_DOMAIN}"

[ $# -ge 1 ] || { sed -n '2,11p' "$0"; exit 1; }
NAME="$1"; shift
DOMAIN="$NAME.$BASE_DOMAIN"
VISIBILITY="--private"
while [ $# -gt 0 ]; do case "$1" in
  -d) DOMAIN="$2"; shift 2 ;;
  --public) VISIBILITY="--public"; shift ;;
  *) sed -n '2,11p' "$0"; exit 1 ;;
esac; done

case "$NAME" in
  *[!a-z0-9-]*|-*|*-|"") echo "!! 名字只能用小写字母、数字和连字符 (它同时是仓库名、Pages 项目名和子域名): $NAME"; exit 1 ;;
esac

SITE="$ROOT/deploy/$NAME"

# 还没有远端 = 还没发布过. 这时先确认 GitHub 上没有同名仓库, 免得做到一半才失败
if ! git -C "$SITE" remote get-url origin >/dev/null 2>&1; then
  if gh repo view "$GITHUB_USER/$NAME" >/dev/null 2>&1; then
    echo "!! GitHub 上已经有仓库 $GITHUB_USER/$NAME, 请换一个名字"; exit 1
  fi
fi

echo "==> 导出台词与图片到 dist/"
python3 "$ROOT/tools/exports/export_json.py"

FIRST=0
if ! git -C "$SITE" remote get-url origin >/dev/null 2>&1; then FIRST=1; fi
if [ ! -d "$SITE/.git" ]; then
  echo "==> 第一次: 建本地仓库 deploy/$NAME"
  mkdir -p "$SITE/.github/workflows"
  git -C "$SITE" init -q -b main 2>/dev/null || { git -C "$SITE" init -q; git -C "$SITE" branch -M main; }
  printf '%s\n' "$DOMAIN" > "$SITE/.domain"
  cat > "$SITE/.github/workflows/deploy.yml" <<'YML'
# 静态站部署流水线 —— 取自 sitegen 的通用流水线, 去掉了 Zola 构建:
#   项目名 <- 仓库名
#   域名   <- .domain 文件
#   站点   <- public/ 目录原样上传
# 需要的 Secrets: CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID (与 sitegen 相同)
name: Deploy to Cloudflare Pages

on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    env:
      CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
      CLOUDFLARE_ACCOUNT_ID: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
      API: https://api.cloudflare.com/client/v4
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Derive project name and domain
        id: vars
        run: |
          echo "project=${GITHUB_REPOSITORY##*/}" >> "$GITHUB_OUTPUT"
          echo "domain=$(tr -d '[:space:]' < .domain)" >> "$GITHUB_OUTPUT"

      - name: Deploy to Pages (auto-create project on first run)
        run: |
          P='${{ steps.vars.outputs.project }}'
          npm install -g wrangler
          if ! curl -sf -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
               "$API/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/$P" >/dev/null; then
            wrangler pages project create "$P" --production-branch=main
          fi
          wrangler pages deploy public --project-name="$P"

      - name: Bind domain and sync DNS (idempotent)
        run: |
          P='${{ steps.vars.outputs.project }}'
          D='${{ steps.vars.outputs.domain }}'

          # 所有 Cloudflare 调用统一走这里: 失败时把 errors 打进日志并中止, 不静默
          cf() {
            local resp
            resp=$(curl -s -X "$1" "$API$2" \
              -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
              -H "Content-Type: application/json" \
              ${3:+--data "$3"})
            if ! echo "$resp" | jq -e '.success == true' >/dev/null; then
              echo "::error::Cloudflare API $1 $2 failed" >&2
              echo "$resp" | jq '.errors' >&2
              return 1
            fi
            echo "$resp"
          }

          # 1) 域名绑定到 Pages 项目 (已绑定则跳过)
          if ! cf GET "/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/$P/domains" \
               | jq -e --arg d "$D" '.result[]? | select(.name == $d)' >/dev/null; then
            cf POST "/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/$P/domains" "{\"name\":\"$D\"}" >/dev/null
            echo "bound $D -> project $P"
          fi

          # 2) 域名 -> Zone: 最长后缀匹配, 不写死任何 zone 名
          Z=$(cf GET "/zones?per_page=50&status=active" \
              | jq -r --arg d "$D" '[.result[] | . as $z
                  | select(($d == $z.name) or ($d | endswith("." + $z.name)))]
                  | sort_by(.name | length) | last // empty | .id')
          if [ -z "$Z" ]; then
            echo "::error::在此账号下找不到 $D 所属的 Zone (检查 Token 的 Zone:Read 覆盖范围)"
            exit 1
          fi

          # 3) CNAME 目标 = 该项目的真实 subdomain
          TARGET=$(cf GET "/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/$P" | jq -r '.result.subdomain')
          if [ -z "$TARGET" ] || [ "$TARGET" = "null" ]; then
            echo "::error::读取 Pages 项目 subdomain 失败"
            exit 1
          fi

          # 4) DNS 记录不存在才写入
          if [ "$(cf GET "/zones/$Z/dns_records?name=$D" | jq '.result | length')" = "0" ]; then
            cf POST "/zones/$Z/dns_records" \
              "{\"type\":\"CNAME\",\"name\":\"$D\",\"content\":\"$TARGET\",\"proxied\":true}" >/dev/null
            echo "CNAME $D -> $TARGET created"
          fi

          echo "site: https://$D"
YML
fi

echo "==> 同步 dist/ -> deploy/$NAME/public/"
mkdir -p "$SITE/public"
rsync -a --delete --exclude '.DS_Store' "$ROOT/dist/" "$SITE/public/"

cd "$SITE"
git add -A
if git diff --cached --quiet; then
  if [ "$FIRST" = "0" ]; then echo "没有变化, 不必发布。"; exit 0; fi
else
  git commit -qm "publish $(date '+%Y-%m-%d %H:%M')"
fi

if [ "$FIRST" = "1" ]; then
  echo "==> 创建 GitHub 仓库并写入 Secrets"
  # 顺序与 sitegen 相同: 先建仓库, 再写 Secrets, 最后 push, 首次流水线不会先红一次
  gh repo create "$GITHUB_USER/$NAME" $VISIBILITY --source=. --remote=origin >/dev/null
  if [ -n "${CLOUDFLARE_API_TOKEN:-}" ] && [ -n "${CLOUDFLARE_ACCOUNT_ID:-}" ]; then
    gh secret set CLOUDFLARE_API_TOKEN  --body "$CLOUDFLARE_API_TOKEN"  -R "$GITHUB_USER/$NAME"
    gh secret set CLOUDFLARE_ACCOUNT_ID --body "$CLOUDFLARE_ACCOUNT_ID" -R "$GITHUB_USER/$NAME"
  else
    echo "!! $CONFIG_FILE 里没有 CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID, 首次流水线会失败"
  fi
  git push -qu origin main
else
  git push -q
fi

echo ""
echo "已推送。流水线进度: https://github.com/$GITHUB_USER/$NAME/actions"
echo "跑完后: https://$(cat .domain)"
