# Glint Cloudflare Pages 一键部署说明（零后端 · 永久免费 HTTPS）

`Executable/cloudflare_pages/` 目录为 **100% 纯端侧离线版 Glint**（已从冻结模型导出精确权重至前端 JS，本地存储与 CSV 导出全部在 iPhone 浏览器本地运行，无需 Python 服务器）。

## 30 秒直接拖拽上线（无需 GitHub）

1. 登录你的 Cloudflare Dashboard（https://dash.cloudflare.com）。
2. 左侧菜单进入 **Workers & Pages → Create（创建）→ Pages → Upload assets（上传资产）**。
3. 给项目起名（如 `glint-eye`），把整个 **`Executable/cloudflare_pages`** 文件夹直接拖进上传框，点击 **Deploy site**。
4. 10 秒后即可获得正式免费 HTTPS 网址：`https://glint-eye.pages.dev`。

## 在 iPhone 上装成全屏独立 App

1. 用 iPhone Safari 打开你的 `https://glint-eye.pages.dev` 网址（正规证书，零弹窗警告，直接支持前置摄像头）。
2. 点击 Safari 底部中间的 **分享按钮 → “添加到主屏幕”**，桌面即刻生成带有专属极简绿环图标的 **Glint** 全屏独立 App。
