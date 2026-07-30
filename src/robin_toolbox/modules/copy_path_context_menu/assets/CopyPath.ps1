param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('FilePath','ParentPath','FolderPath','ShortcutTarget')]
    [string]$Mode,
    [Parameter(Mandatory=$true)]
    [string]$Path
)
$Value = switch ($Mode) {
    'FilePath' { $Path }
    'ParentPath' { [System.IO.Path]::GetDirectoryName($Path) }
    'FolderPath' { $Path }
    'ShortcutTarget' {
        $Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
        $Shortcut.TargetPath
    }
}
if (-not [string]::IsNullOrWhiteSpace($Value)) {
    Set-Clipboard -Value $Value
}
