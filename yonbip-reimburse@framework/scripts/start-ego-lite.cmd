@echo off
rem start-ego-lite.cmd — 经桌面进程启动 ego lite
rem 用法：explorer.exe "<技能目录>\scripts\start-ego-lite.cmd"（或复制到桌面后运行）
rem 原因：从会话 shell 直接启动 ego.exe 会被环境限制导致 GPU/网络子进程被拒、窗口白屏未响应；
rem       由 explorer 启动本 cmd 再 start ego.exe（桌面进程树）可正常启动。
start "" "%LOCALAPPDATA%\Citro Labs\ego lite\Application\ego.exe" --startup-ego-browser-service
