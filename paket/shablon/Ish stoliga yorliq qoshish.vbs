Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
papka = fso.GetParentFolderName(WScript.ScriptFullName)
Set s = sh.CreateShortcut(sh.SpecialFolders("Desktop") & "\Bilimjon Studio.lnk")
s.TargetPath = papka & "\ilova\python\pythonw.exe"
s.Arguments = """" & papka & "\ilova\MatematikaVideo.py"""
s.WorkingDirectory = papka
s.IconLocation = papka & "\ilova\python\pythonw.exe,0"
s.Save
MsgBox "Tayyor! Ish stolida ""Bilimjon Studio"" belgisi paydo bo'ldi.", 64, "Bilimjon Studio"
