# Myworkbuddy EXE 云构建包

这个目录包含一个 GitHub Actions 工作流，会在 Windows 构建机上用 PyInstaller 生成 EXE。

## 构建步骤
1. 解压本 ZIP。
2. 打开 https://github.com/new 新建仓库（Public 仓库构建分钟数免费）。
3. 把解压后的**所有文件**上传到仓库根目录，确保包含 `.github/workflows/build-exe.yml`。
4. 进入仓库 **Actions → Build Windows EXE → Run workflow**。
5. 构建完成后，在该次运行页面底部 **Artifacts** 下载 `myworkbuddy-exe.zip`，解压得到 `MyworkbuddyApp.exe`。

说明：Python 依赖请写入 `requirements.txt`；如果需要界面程序，把入口脚本改成带 GUI 的版本，并给 PyInstaller 加 `--windowed`。