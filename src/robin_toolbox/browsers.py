"""Local browser discovery and validated clipboard preferences."""
import os
from pathlib import Path


def discover():
    candidates = []
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(hive, r'SOFTWARE\Clients\StartMenuInternet', 0, winreg.KEY_READ | view) as key:
                        for index in range(winreg.QueryInfoKey(key)[0]):
                            child = winreg.EnumKey(key, index)
                            with winreg.OpenKey(key, child) as browser:
                                name = winreg.QueryValue(browser, None)
                                command = winreg.QueryValue(browser, r'shell\open\command').strip()
                                path = command.split('"')[1] if command.startswith('"') else command
                                candidates.append((name, path))
                except OSError:
                    continue
    except ImportError:
        pass
    for root in (os.environ.get('ProgramFiles', 'C:/Program Files'),
                 os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)'),
                 os.environ.get('LOCALAPPDATA', '')):
        for name, relative in (('Cent Browser', 'CentBrowser/Application/chrome.exe'),
                               ('Cent Browser', 'CentBrowser/Application/__chrome.exe'),
                               ('Cent Browser', 'CentBrowser/Application/centbrowser.exe'),
                               ('Google Chrome', 'Google/Chrome/Application/chrome.exe'),
                               ('Microsoft Edge', 'Microsoft/Edge/Application/msedge.exe'),
                               ('Firefox', 'Mozilla Firefox/firefox.exe')):
            candidates.append((name, str(Path(root) / relative)))
    result, seen = [], set()
    for name, path in candidates:
        if Path(path).name.lower() == 'iexplore.exe':
            continue
        if Path(path).name == '__chrome.exe' and (Path(path).parent / 'chrome.exe').is_file():
            continue
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized not in seen and Path(path).is_file():
            seen.add(normalized)
            result.append({'id': normalized, 'name': name, 'path': path, 'visible': True})
    return result


def defaults():
    return {'poll_interval_ms': 500, 'popup_timeout_seconds': 15,
            'browsers': discover(), 'default_browser': '', 'auto_open': False}


def validate(config):
    result = dict(config)
    result['poll_interval_ms'] = int(config.get('poll_interval_ms', 500))
    result['popup_timeout_seconds'] = int(config.get('popup_timeout_seconds', 15))
    if not 200 <= result['poll_interval_ms'] <= 5000:
        raise ValueError('检查间隔必须在 200–5000 毫秒之间')
    if not 0 <= result['popup_timeout_seconds'] <= 60:
        raise ValueError('停留时间必须在 0–60 秒之间')
    browsers, ids, paths = [], set(), set()
    for entry in config.get('browsers', []):
        entry = dict(entry)
        name, path = str(entry.get('name', '')).strip(), str(entry.get('path', '')).strip()
        identity = str(entry.get('id', '')).strip()
        if not identity or identity in ids or not name:
            raise ValueError('浏览器名称不能为空，且每项标识必须唯一')
        if not Path(path).is_absolute() or Path(path).suffix.lower() != '.exe' or not Path(path).is_file():
            raise ValueError(f'{name}：请选择有效的浏览器 EXE 文件')
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in paths:
            raise ValueError(f'{name}：该浏览器已经添加')
        if not isinstance(entry.get('visible', True), bool):
            raise ValueError('显示选项必须为布尔值')
        ids.add(identity); paths.add(normalized)
        browsers.append({**entry, 'name': name, 'path': path, 'visible': entry.get('visible', True)})
    default = config.get('default_browser', '')
    if default and default not in ids:
        raise ValueError('默认浏览器已被删除，请重新选择')
    if config.get('auto_open', False) and not default:
        raise ValueError('请先选择工具箱的默认浏览器，再开启自动打开')
    result.update(browsers=browsers, default_browser=default, auto_open=bool(config.get('auto_open', False)))
    return result
