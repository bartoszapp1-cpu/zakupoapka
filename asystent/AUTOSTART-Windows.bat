@echo off
rem Dodaje asystenta do autostartu: uruchomi sie sam po wlaczeniu komputera.
set LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Asystent okazji.lnk
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%'); $s.TargetPath='%~dp0START-Windows.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
echo Dodano. Asystent wlaczy sie sam po starcie komputera (zminimalizowany).
echo Aby to cofnac, usun skrot "Asystent okazji" z folderu Autostart.
pause
