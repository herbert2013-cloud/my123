# Myworkbuddy APK 云构建包

这个目录包含一个可直接用 GitHub Actions 构建的 Android WebView 工程。

## 构建步骤
1. 解压本 ZIP。
2. 打开 https://github.com/new 新建仓库（Public 仓库构建分钟数免费）。
3. 把解压后的**所有文件**上传到仓库根目录，确保包含 `.github/workflows/build-apk.yml`。
4. 进入仓库 **Actions → Build Android APK → Run workflow**。
5. 构建完成后，在该次运行页面底部 **Artifacts** 下载 `myworkbuddy-apk.zip`，解压得到 `Myworkbuddy.apk`。

说明：默认输出 debug 签名 APK，可直接安装；正式发布请在 `app/build.gradle` 配置自己的签名证书，并把密钥放进 GitHub Secrets。