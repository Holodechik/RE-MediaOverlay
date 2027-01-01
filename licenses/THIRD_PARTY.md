# Сторонние компоненты

- Tabler Icons, Paweł Kuna. Условия MIT и уведомление об авторских правах находятся в src/assets/Tabler-MIT.txt.
- Python 3.15.3. Текст лицензии находится в licenses/Python.txt.
- Qt for Python, PySide6 и Shiboken 6.12.1. Варианты лицензирования описаны на https://doc.qt.io/qtforpython-6/licenses.html. Тексты GNU LGPL v3 и GPL v3 находятся в licenses/. Исходники библиотек доступны в https://code.qt.io/cgit/pyside/pyside-setup.git/ и https://code.qt.io/cgit/qt/. Для пересборки с заменёнными библиотеками установите совместимые пакеты в .venv и запустите scripts/build_exe.bat.
- PyWinRT, pycaw, comtypes, psutil и typing_extensions. Уведомления авторов находятся в licenses/.

Лицензии сторонних компонентов относятся к соответствующим компонентам. Этот файл не устанавливает лицензию на собственный код приложения.

Для подключения Яндекс Музыки используется [yandex-music 3.3.1](https://pypi.org/project/yandex-music/3.3.1/) (LGPL-3.0). Лицензии библиотеки и зависимостей requests, idna, certifi, PySocks, charset_normalizer и urllib3 включены в licenses/. Для замены библиотеки измените версию в requirements.txt и пересоберите проект.
