# 手机计算器 APK 云端免费打包完整指南

## 一、概述

本指南教你如何利用 **GitHub Actions** 免费云端构建手机计算器 APK，无需在本地安装 Android Studio、JDK 或 Android SDK，整个过程在浏览器中完成，生成的 PDF 为矢量文本，可无限放大清晰查看。

---

## 二、交付物说明

| 项目 | 说明 |
|------|------|
| 构建包 | Myworkbuddy-apk-build-20261201-0823.zip |
| 包含内容 | Android Studio 工程源码、Gradle 配置、GitHub Actions 工作流、本地打包脚本 |
| 输出产物 | app-debug.apk（可直接安装到 Android 手机） |

---

## 三、推荐方案：GitHub Actions 云端构建（完全免费）

GitHub 为公开仓库提供每月 **2000 分钟** 免费构建时间，足够编译数百次 APK。

### 步骤 1：准备 GitHub 仓库

1. 注册/登录 [GitHub](https://github.com)（免费）
2. 新建一个 **公开仓库（Public Repository）**
3. 将构建包 `Myworkbuddy-apk-build-20261201-0823.zip` 解压后的所有文件上传到该仓库

### 步骤 2：触发自动构建

1. 代码推送后，GitHub Actions 会自动检测仓库中 `.github/workflows/` 下的构建配置
2. 进入仓库页面 → 点击顶部 **Actions** 标签
3. 找到 `Build APK` 工作流，点击运行（或等待自动触发）
4. 等待构建完成，状态显示绿色勾号即代表成功

### 步骤 3：下载 APK

1. 点击成功的构建运行记录进入详情页
2. 在右侧 **Artifacts**（构件）区域下载 `app-debug.apk`
3. 将 APK 传输到手机（微信、钉钉、网盘或数据线均可）
4. 在手机上点击安装，并在系统提示中允许“安装未知来源应用”

---

## 四、可选方案：在 Myworkbuddy 中一键触发构建

如果你希望直接在 Myworkbuddy 界面点击按钮构建并下载：

1. **生成 GitHub Personal Access Token (Classic)**
   - 路径：Settings → Developer settings → Personal access tokens → Generate new token (classic)
   - 权限：勾选 `repo`、`workflow`
   - 复制生成的 Token
2. 在 Myworkbuddy 中打开 **「导出与交付 → 云构建」**
3. 填入 GitHub Token，选择对应的 GitHub 仓库
4. 点击 **「开始构建」**，等待完成后界面会直接弹出「下载 APK」按钮

---

## 五、其它免费云端 CI 平台备选

| 平台 | 免费额度 | 特点 |
|------|----------|------|
| GitLab CI/CD | 400 分钟/月 | 私有仓库也免费 |
| Bitrise | 200 次/月 | 移动端专用，界面友好 |
| Codemagic | 500 分钟/月 | 支持 Flutter 和原生 Android |
| CircleCI | 约 1000 分钟/月 | 通用 CI 服务 |

只需将代码推送到对应平台并复制相应的 CI 配置文件，原理与 GitHub Actions 完全一致。

---

## 六、计算器功能简介

- 基础四则运算（+ − × ÷）
- 百分号、正负号、小数点
- 清除（C）、退格（⌫）
- 结果历史栏（最近 5 条记录）
- Material 3 设计，深色/浅色模式跟随系统

---

## 七、注意事项

1. 首次构建约需 2–3 分钟，后续利用缓存约 1 分钟即可完成。
2. 下载的 `app-debug.apk` 为调试版，适合个人测试使用。
3. 如需正式发布，请使用 **Release 签名包**（`assembleRelease`）并配置代码混淆与签名文件。
4. 若构建失败，请查看 GitHub Actions 的日志输出以定位错误原因。

---

## 八、结语

通过以上步骤，你即可在不安装任何本地开发环境的情况下，利用云端免费工具生成手机计算器 APK 并安装使用。如需进一步定制图标、包名或功能，可修改工程中的 `app/build.gradle.kts` 与资源文件后再次构建。
