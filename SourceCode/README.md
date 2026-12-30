# Glint — 源码与运行环境说明（终版 V7.6.3）

> **当前版本**：**V7.6.3**（Commit `e6558e1`）  
> **系统形态**：Windows 11 极简磨砂玻璃桌面端（实时后台 OpenCV 视觉采集 + 冻结轻量 AI 纯 NumPy 推理 + Win32 四边穿透呼吸护眼灯 + 全局热键与自然空窗微休息提醒），同时保留 Web 移动仿真端、局域网 HTTPS 真机服务与 Cloudflare Pages 纯静态独立包。

---

## 1. 开发与运行环境

| 类别 | 实测环境 / 版本说明 |
| :--- | :--- |
| **操作系统** | Windows 11（桌面端主程序、模型训练与本地服务）；iOS 17 / 18 Safari（移动 Web/PWA 演示） |
| **Python 版本** | Python 3.11.9（兼容 Python 3.11+） |
| **桌面端核心库** | `opencv-python`（实测 `5.0.0.93`，要求 `>=4.10.0`）、`pillow`（实测 `12.2.0` / `12.3.0`，要求 `>=10.0.0`）、`numpy`（实测 `2.4.6`，要求 `>=1.26.0`） |
| **Python 标准库** | `tkinter`（桌面卡片界面）、`sqlite3`（本地历史会话与统计持久化）、`ctypes`（Win32 穿透护眼灯、全局热键与 `GetLastInputInfo` 键鼠空窗检测） |
| **模型训练与评估** | `scikit-learn`（实测 `1.9.1`，要求 `>=1.5.0`）、`pandas`（实测 `3.0.6`，要求 `>=2.2.0`）、`matplotlib`（实测 `3.11.2`，要求 `>=3.9.0`）、`joblib`（实测 `1.6.0`，要求 `>=1.4.0`） |
| **Web 后端与 HTTPS** | `starlette`（实测 `0.38.6` / `1.7.0`，要求 `>=0.38.0`）、`uvicorn`（实测 `0.30.6` / `0.54.0`，要求 `>=0.30.0`）、`cryptography`（实测 `50.0.2`，要求 `>=42.0.0`） |

---

## 2. 虚拟环境创建与依赖安装

在项目根目录（`Glint/` 或提交包 `项目源码/` 目录）打开 PowerShell，执行以下命令创建虚拟环境并安装全部依赖：

```powershell
# 1. 创建虚拟环境
python -m venv .venv

# 2. 激活虚拟环境（可选）
.\.venv\Scripts\Activate.ps1

# 3. 安装全部依赖（覆盖桌面端、模型训练、Web 后端与测试套件）
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r SourceCode\requirements.txt
```

> 若新环境直接使用系统 Python 3.11，也可直接执行 `pip install -r SourceCode\requirements.txt`。安装完成后即可直接启动 V7.6.3 桌面端并运行自动化测试套件，零 `ModuleNotFoundError`。

---

## 3. 分步启动与使用说明

### 3.1 启动 V7.6.3 Windows 桌面端（推荐）

- **方式一（双击一键启动）**：双击 `Executable/启动Glint桌面版.cmd`（脚本会自动探测本地 `.venv` 内的 `pythonw.exe`，未找到时自动回退至系统 `pythonw` 或 `python`）。
- **方式二（命令行启动）**：在项目根目录执行：

```powershell
# 启动并立即开启后台摄像头视觉监测
python SourceCode\desktop\glint_desktop.py --autostart

# 无摄像头环境可使用仿真模式体验完整交互
python SourceCode\desktop\glint_desktop.py --autostart --sim
```

### 3.2 核心功能与全局热键

- **极简磨砂玻璃单卡片 UI**：支持状态总览、专注统计与个性化护眼灯设置，内置 HSV 调色盘与亮度/呼吸节律调节，最小化至任务栏或系统托盘后后台持续守护。
- **零侵入视觉感知与纯 NumPy 推理**：后台线程通过 OpenCV 采集眼部眨眼频率与疲劳特征，全部计算在本地完成，不上传任何图像数据；桌面端直接加载 `SourceCode/ml/models/model_weights.json` 执行纯 NumPy 推理，低内存占用、毫秒级响应。
- **Win32 四边穿透呼吸护眼灯与自然空窗提醒**：根据实时疲劳等级自动触发屏幕四边鼠标穿透式呼吸光晕，并结合 Win32 `GetLastInputInfo` 键鼠停顿检测，在用户操作自然空窗呈现 60 秒远眺圆环与双态磁吸侧边小条。
- **全局热键（系统级随时响应）**：
  - `Ctrl + Alt + G`：快速唤起 / 隐藏 Glint 主卡片窗口
  - `Ctrl + Alt + L`：一键开启 / 关闭四边穿透呼吸护眼灯
  - `Ctrl + Alt + R`：立即触发 / 重置 60 秒远眺微休息引导

### 3.3 复现轻量 AI 模型训练与权重导出

```powershell
.\.venv\Scripts\python.exe SourceCode\ml\train_and_audit.py
.\.venv\Scripts\python.exe SourceCode\ml\export_web_standalone.py
```

运行后将在 `SourceCode/ml/models/` 导出 `glint_fatigue_model.joblib`、`model_metadata.json` 与桌面端纯 NumPy 权重 `model_weights.json`。

### 3.4 启动 Web 移动仿真与局域网 HTTPS 服务（可选）

- **本地桌面浏览器预览**：双击 `Executable/启动Glint.cmd`，浏览器自动访问 `http://127.0.0.1:8000`。
- **局域网 iPhone 真机 HTTPS 预览**：双击 `Executable/启动Glint_iPhone真机HTTPS.cmd`，在同一 Wi-Fi 下的 iPhone Safari 访问终端输出的 `https://<局域网IP>:8443`。
- **纯静态独立部署包**：位于 `Executable/cloudflare_pages/`，可直接部署至 Cloudflare Pages 或任意静态托管平台。

---

## 4. 自动化回归测试

在项目根目录执行以下测试命令，验证桌面端核心逻辑、视觉/推理管线、Web 服务与静态独立包：

```powershell
# 1. V7.6.3 桌面端核心功能与延迟基准回归测试
python SourceCode\tests\test_v40_desktop.py

# 2. Web 服务与全链路发布回归测试
.\.venv\Scripts\python.exe SourceCode\tests\test_v30_release.py

# 3. Cloudflare 静态独立包完整性测试
.\.venv\Scripts\python.exe SourceCode\tests\test_cloudflare_bundle.py
```

---

## 5. 目录结构说明

```text
.
├── Executable/                          # 一键启动脚本与静态部署包
│   ├── 启动Glint桌面版.cmd              # 启动 V7.6.3 Windows 桌面端（自动探测 .venv / pythonw）
│   ├── 启动Glint.cmd                    # 启动本地 Web 服务（127.0.0.1:8000）
│   ├── 启动Glint_iPhone真机HTTPS.cmd    # 启动局域网 HTTPS 真机服务（8443）
│   ├── 体验V0.2原型.cmd                 # 启动早期 V0.2 交互原型
│   ├── CloudflarePages部署说明.md       # 纯静态部署说明
│   └── cloudflare_pages/                # 纯静态独立部署文件包
└── SourceCode/                          # 完整源代码与测试套件
    ├── README.md                        # 本说明文档
    ├── requirements.txt                 # 完整 Python 依赖清单（含实测版本）
    ├── desktop/                         # V7.6.3 Windows 桌面端核心源码
    │   ├── glint_desktop.py             # 主程序入口、卡片 UI、全局热键与托盘控制
    │   ├── vision_desktop.py            # OpenCV 后台视觉采集与疲劳特征提取
    │   ├── inference_numpy.py           # 冻结轻量 AI 模型纯 NumPy 推理引擎
    │   ├── edge_overlay.py              # Win32 四边鼠标穿透呼吸护眼灯
    │   ├── glass_widgets.py             # 磨砂玻璃自定义控件与 HSV 调色盘
    │   ├── prism_card_renderer.py       # 卡片渐变与高斯模糊渲染器
    │   ├── win32_shell.py               # Win32 窗口样式、热键与键鼠空窗检测
    │   ├── sound_chime.py               # 轻柔微休息提示音合成
    │   └── build_icon.py                # 应用图标生成工具
    ├── ml/                              # 轻量 AI 模型训练、公平性审计与权重导出
    ├── backend/                         # Starlette/Uvicorn Web 后端与 HTTPS 启动器
    ├── frontend/                        # 移动 Web/PWA 前端页面
    ├── prototype_v02/                   # 早期 V0.2 交互原型源码
    └── tests/                           # 自动化回归测试与图表渲染脚本
```
