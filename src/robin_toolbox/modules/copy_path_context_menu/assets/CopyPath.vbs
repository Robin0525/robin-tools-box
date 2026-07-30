Option Explicit
Dim mode, selectedPath, shell, fso, ps1, command
If WScript.Arguments.Count < 2 Then WScript.Quit 2
mode = WScript.Arguments(0)
selectedPath = WScript.Arguments(1)
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
ps1 = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "CopyPath.ps1")
command = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File " & Q(ps1) & " -Mode " & Q(mode) & " -Path " & Q(selectedPath)
shell.Run command, 0, True

Function Q(value)
  Q = Chr(34) & Replace(value, Chr(34), Chr(34) & Chr(34)) & Chr(34)
End Function
