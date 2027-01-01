"""Short contextual help for Settings. Keys are independent of translated captions."""

from html import escape

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QPoint,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QColor,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QTextDocument,
)
from PySide6.QtWidgets import QApplication, QWidget

# Russian and English texts are kept side by side to make changes easy to review.
HELP = {
    "osd_enabled": (
        "В Windows 11 панель RE:MediaOverlay дополняет системный индикатор громкости, в Windows 10 заменяет его. Ползунок меняет громкость всей системы.",
        "The RE:MediaOverlay flyout appears alongside the Windows 11 volume indicator and replaces it on Windows 10. The slider changes system volume.",
    ),
    "osd_on_change": (
        "Включите, чтобы панель открывалась при смене песни или источника. Если выключить, открытая панель всё равно обновится. Громкость и медиаклавиши работают как обычно.",
        "Open the flyout when the track or player changes. When off, an open flyout still updates. Volume and media keys keep working.",
    ),
    "osd_position": (
        "Выберите угол основного монитора для всплывающей панели. Обычный плеер останется на своём месте.",
        "Chooses a corner of the main display for the flyout. The player itself stays in place.",
    ),
    "osd_duration": (
        "Через сколько секунд панель скроется после последнего действия. Пока указатель над панелью, она остаётся открытой.",
        "How long the flyout stays visible after your last action. It stays open while the pointer is over it.",
    ),
    "osd_preview": (
        "Показывает панель в выбранном углу. Громкость не меняется, пока вы не тронете ползунок или динамик.",
        "Shows the flyout in the selected corner. The preview leaves volume unchanged until you use the slider or speaker.",
    ),
    "player_page": (
        "Язык, положение окна, приоритетный плеер и автоматический переход в мини-режим.",
        "Language, window behavior, preferred player and automatic switching to mini mode.",
    ),
    "visual_page": (
        "Рисунок фона, анимация кисти, прозрачность и сохранённые профили оформления.",
        "Background art, brush animation, transparency and saved appearance profiles.",
    ),
    "lyrics_page": (
        "Поиск текста, караоке, локальные файлы LRC и синхронизация строк с музыкой.",
        "Lyric search, karaoke, local LRC files and syncing lyrics with the music.",
    ),
    "control_page": (
        "Панель громкости, горячие клавиши, журналы работы и возврат окна на экран.",
        "Volume panel, keyboard shortcuts, log files and returning the window to the desktop.",
    ),
    "language": (
        "Меняет язык меню, кнопок и подсказок сразу. Названия песен и текст остаются на языке источника.",
        "Changes menus, buttons and tips immediately. Song titles and lyrics stay in their original language.",
    ),
    "always_top": (
        "Закрепляет плеер поверх других окон, даже когда вы работаете в другом приложении.",
        "Keeps the player above other windows even when you switch to another app.",
    ),
    "click_through": (
        "Клики получает окно под плеером. Чтобы снова управлять плеером мышью, выключите режим здесь или через значок в трее.",
        "Clicks go to the window behind the player. To use the mouse on the player again, turn this off here or from the system tray.",
    ),
    "auto_hide": (
        "Скрывает виджет, когда игра или другое приложение занимает весь экран. При выходе из полноэкранного режима виджет возвращается.",
        "Hides the widget when a game or another app fills the screen. The widget returns when you leave full screen.",
    ),
    "autostart": (
        "Запускает плеер при входе в Windows. Если включена замена системной панели, он стартует в трее. Открыть плеер можно по значку R.",
        "Starts the player when you sign in to Windows. With flyout replacement enabled it starts in the tray. Click the R icon to open the player.",
    ),
    "close_on_x": (
        "Если включено, кнопка × на плеере завершает RE:MediaOverlay. Если выключено, она скрывает виджет. Вернуть его можно через значок в трее.",
        "When on, the player’s × button quits RE:MediaOverlay. When off, it hides the widget. Click the tray icon to bring it back.",
    ),
    "snap_edges": (
        "При перетаскивании окно ровно встаёт у края рабочей области, если до него осталось 12 пикселей или меньше.",
        "While dragging, the window snaps into alignment when it comes within 12 pixels of a desktop edge.",
    ),
    "priority": (
        "В автоматическом режиме плеер остаётся привязан к выбранному приложению, пока оно играет. Ручной выбор источника важнее этой настройки.",
        "In automatic mode the widget follows this app while it is playing. Choosing a source manually overrides this preference.",
    ),
    "render_threads": (
        "Ограничивает число одновременных фоновых задач для чернил, фона и предзагрузки обложек. Уже начатые задачи могут завершиться.",
        "Caps concurrent background jobs for ink, artwork and preloading. Running jobs can finish.",
    ),
    "render_fps": (
        "Ограничивает частоту кадров открытия, закрытия, сворачивания и смены фона. Длительность перехода сохраняется.",
        "Caps frame updates for opening, closing, folding and background transitions without changing their duration.",
    ),
    "edge_fps": (
        "Задаёт частоту обновления чернильных краёв отдельно от переходов. При высокой нагрузке кадры могут обновляться реже.",
        "Sets the target frame rate for ink edges independently of transitions. Actual frame rates can be lower under load.",
    ),
    "render_device": (
        "Выбирает устройство для расчёта чернильных краёв. Видеокарте нужен OpenCL. При ошибке расчёты продолжит процессор.",
        "Chooses the device for ink edges. GPU rendering requires OpenCL. The CPU takes over if GPU rendering fails.",
    ),
    "eco": (
        "Снижает нагрузку на ПК. Позиция обновляется реже, фон появляется сразу, а строки меняются без плавной прокрутки и размытия.",
        "Reduces CPU use. Playback position updates less often, the background appears immediately and lyrics change without scrolling or blur.",
    ),
    "idle_compact": (
        "Сворачивает виджет в мини-плеер после паузы в управлении. Дважды щёлкните по мини-плееру, чтобы вернуть полный размер.",
        "Switches to the mini player after a period of inactivity. Double-click the mini player to restore the full view.",
    ),
    "idle_delay": (
        "Через сколько секунд плеер уменьшится сам. Отсчёт идёт, когда курсор вне плеера и настройки закрыты. Включите уменьшение при бездействии.",
        "Sets how long to wait before shrinking. The countdown runs with the pointer outside the player and settings closed. Enable automatic shrinking first.",
    ),
    "mini_transparency": (
        "Чем выше значение, тем лучше виден рабочий стол сквозь фон мини-плеера. Обложка и текст сохраняют яркость.",
        "Higher values reveal more of the desktop through the mini player background. Cover art and text stay bright.",
    ),
    "background_style": (
        "Выбирает способ создания фона. Параметры кисти доступны только для варианта «Мазки кистью».",
        "Chooses how the background is drawn. Brush settings are available only with Brush strokes.",
    ),
    "ink_edges": (
        "Чернила плавно меняют форму краёв плеера, мини-плеера и панели Windows. Если выключить эффект или включить режим слабого ПК, края останутся скруглёнными.",
        "Ink flows around the edges of the player, mini player and Windows flyout. The edges stay rounded when this effect is off or Low power mode is on.",
    ),
    "ink_out": (
        "Как далеко чернила могут выйти за край окна. Размер плеера и область клика не меняются.",
        "Limits how far ink spreads outside the window. Player size and click targets stay the same.",
    ),
    "ink_in": (
        "Как далеко край отступает внутрь плеера. Обложка, текст и кнопки сохраняют свою форму.",
        "Limits how far the edge recedes into the player. The cover, text and buttons keep their shape.",
    ),
    "ink_speed": (
        "Как быстро пятна растут и отступают. Не влияет на смену фона или субтитры.",
        "Controls how fast the blots grow and recede. Background transitions and lyrics are unaffected.",
    ),
    "ink_density": (
        "Регулирует прозрачность растекающихся краёв. В наплывах продолжается рисунок фона плеера.",
        "Controls the opacity of the spreading edges. The player artwork continues into each pool.",
    ),
    "ink_quality": (
        "Меняет детализацию края и нагрузку на компьютер. Размер пятен и скорость задаются отдельно.",
        "Controls edge detail and processing cost. Blot size and flow speed are set separately.",
    ),
    "ink_size": (
        "Малые значения дают мелкие капли. Большие объединяют их в широкие наплывы.",
        "Lower values create finer droplets. Higher values merge them into broader pools.",
    ),
    "dynamic_colors": (
        "Подбирает цвет подложки и акценты интерфейса по обложке. Если выключить, у кнопок и текста будет постоянный акцентный цвет.",
        "Matches the panel and accent colors to the artwork. Turn this off to keep a fixed accent on controls and text.",
    ),
    "brush_detail": (
        "Меняет сам рисунок. На минимуме меньше мелких деталей, на максимуме цвета и контуры обложки задают направление мазков.",
        "Changes the finished painting. Minimum reduces fine details. Maximum uses the artwork’s colors and contours to guide the strokes.",
    ),
    "draw_brush": (
        "При смене трека новый рисунок постепенно закрывает предыдущий. Выключите, чтобы сразу видеть готовый фон. В режиме слабого ПК анимация отключена.",
        "Paints over the previous background when the track changes. Turn it off to show the finished picture immediately. Low-power mode skips the animation.",
    ),
    "brush_power": (
        "Меняет ход отрисовки. Низкая быстро открывает фон, средняя рисует по слоям, максимальная показывает отдельные мазки. «Персонально» открывает ручные настройки.",
        "Controls the reveal. Low sweeps across the canvas, Medium paints in layers and Maximum shows individual strokes. Custom opens manual controls.",
    ),
    "brush_method": (
        "Выберите быстрый проход, четыре слоя или отдельные мазки. Вариант «По мазкам» открывает настройку числа кистей, скорости деталей и блеска.",
        "Choose a quick sweep, four layers or individual strokes. Stroke by stroke unlocks brush count, detail speed and wet paint sheen.",
    ),
    "brush_speed": (
        "Меняет скорость всех движений кисти. При 200% движения вдвое быстрее, при 50% вдвое медленнее. Длина пауз сохраняется.",
        "Sets the speed of all brush movements. At 200% they run twice as fast, at 50% half as fast. Pauses keep their length.",
    ),
    "brush_width": (
        "Чем шире след, тем меньше проходов нужно, чтобы закрыть холст. В режиме «По мазкам» влияет только на первый проход.",
        "Wider strokes cover the canvas in fewer passes. In Stroke by stroke this only affects the initial sweep.",
    ),
    "brush_curve": (
        "Увеличивает изгиб границ между полосами краски. При 0% они прямые. В режиме «По мазкам» меняет только первый проход.",
        "Bends the edges between bands of paint. At 0% the edges are straight. In Stroke by stroke this only changes the initial sweep.",
    ),
    "brush_bristles": (
        "Чем выше значение, тем больше тонких следов щетины на движущемся крае кисти. В режиме «По мазкам» влияет на первый проход.",
        "Higher values add finer bristle marks along the moving brush edge. In Stroke by stroke this affects the initial sweep.",
    ),
    "brush_pause": (
        "Задаёт паузу в миллисекундах после широкого мазка. Пока одна кисть ждёт, остальные могут продолжать рисовать.",
        "Sets the delay in milliseconds after a broad stroke. Other brushes can keep painting during the pause.",
    ),
    "brush_parallel": (
        "Одна кисть рисует мазки по очереди. Чем больше кистей работает одновременно, тем быстрее готов фон и тем выше нагрузка во время отрисовки.",
        "At 1, strokes appear one at a time. More brushes paint in parallel, finishing sooner and using more CPU while the background is drawn.",
    ),
    "brush_fine_speed": (
        "Ускоряет или замедляет тонкие штрихи, блики и капли относительно общей скорости кисти. Крупные мазки сохраняют свой темп.",
        "Speeds up or slows down fine lines, highlights and droplets relative to the main brush speed. Broad strokes keep their pace.",
    ),
    "brush_sheen": (
        "Меняет яркость блика на движущемся крае свежего мазка. При 0% блик исчезает. Готовый рисунок остаётся прежним.",
        "Controls the glint on the moving edge of wet paint. At 0% the glint disappears. The finished painting stays the same.",
    ),
    "preview": (
        "Заново рисует фон текущей песни с выбранными параметрами. Так можно проверить ползунки, не переключая трек.",
        "Replays the current song’s background with the selected settings. Use this to try slider changes without switching tracks.",
    ),
    "finish_brush": (
        "Сразу показывает готовый рисунок текущей песни. На следующем треке анимация снова запустится.",
        "Shows the finished painting immediately for this song. The animation will play again on the next track.",
    ),
    "player_transparency": (
        "Позволяет видеть окна за фоном большого плеера. Чем выше значение, тем прозрачнее фон. Для мини-плеера есть отдельный ползунок.",
        "Reveals windows behind the full player. Higher values make its background more transparent. The mini player has a separate slider.",
    ),
    "opacity": (
        "Регулирует плотность тонировки поверх рисунка. Увеличьте значение, если яркий фон мешает читать текст. Уменьшите, чтобы лучше видеть мазки.",
        "Controls the tint over the artwork. Raise it to make lyrics easier to read on bright backgrounds. Lower it to reveal more brushwork.",
    ),
    "blur": (
        "Смягчает мелкие детали рисунка и переходы цвета на фоне. Обложка, кнопки и текст остаются чёткими. На однотонный фон не влияет.",
        "Softens fine details and color transitions in the background. The cover, buttons and text stay sharp. Has no effect on a solid background.",
    ),
    "glow": (
        "Меняет яркость цветных пятен света на фоне. При 0% свечение исчезает. На однотонном фоне оно всегда выключено.",
        "Adjusts the pools of colored light on the background. Set it to 0% to remove the glow. Solid backgrounds always have it off.",
    ),
    "panel_tint": (
        "Усиливает цветовой акцент на панели громкости и в списке плееров. Чем выше значение, тем насыщеннее их оттенок.",
        "Controls the accent on the volume panel and player list. Higher values make the tint more saturated.",
    ),
    "profile": (
        "Выбирает одно из трёх мест для оформления. Чтобы поменять вид плеера, выберите сохранённый профиль и нажмите «Применить».",
        "Selects one of three appearance slots. To change the player’s look, select a saved profile and click Apply.",
    ),
    "save_profile": (
        "Запоминает фон, кисть, прозрачность и оформление строк в выбранном профиле. Повторное сохранение заменяет предыдущие значения.",
        "Stores the background, brush, transparency and lyric styling in this slot. Saving again replaces the previous values.",
    ),
    "load_profile": (
        "Восстанавливает оформление из выбранного профиля. Горячие клавиши и сдвиг текста сохранятся. Для пустого профиля кнопка недоступна.",
        "Restores the selected appearance. Shortcuts and lyric timing stay unchanged. Save a profile first to enable this button.",
    ),
    "lyrics_auto": (
        "Показывает синхронные строки в основном и мини-плеере. Если текста нет или настройка выключена, панель исчезает.",
        "Shows synced lyrics in both player sizes. The lyrics panel disappears when lyrics are unavailable or this is off.",
    ),
    "karaoke": (
        "Подсвечивает слова по мере исполнения. При поиске предпочтение получает текст с метками времени для слов. Если их нет, выделяется вся строка.",
        "Highlights words as they are sung. Searches prioritize word timing. If only line timing is available, the whole line is highlighted.",
    ),
    "blur_lines": (
        "Смягчает строки, удалённые от текущей, в большом плеере. Текущая строка остаётся чёткой. В режиме слабого ПК эффект выключен.",
        "Blurs lines farther from the current one in the full player. The current line stays sharp. Low-power mode disables this effect.",
    ),
    "online_lyrics": (
        "Разрешает искать текст по данным трека в онлайн-сервисах. Если выключить, останутся локальные LRC-файлы и ранее сохранённые тексты.",
        "Lets the player search online services using track details. Turn it off to use only local LRC files and cached lyrics.",
    ),
    "song_shift": (
        "Поправка только для текущей песни. Она складывается с общим сдвигом. При +500 мс слова появятся на полсекунды раньше, при −500 мс позже.",
        "Adjusts this song only, on top of the global offset. +500 ms shows lyrics half a second earlier and −500 ms half a second later.",
    ),
    "import_button": (
        "Привязывает к текущей песне файл LRC до 500 КБ. Нужны хотя бы две строки с метками времени. Локальный текст получит приоритет.",
        "Links an LRC file up to 500 KB to this song. It needs at least two timestamped lines. Local lyrics take priority.",
    ),
    "revert_button": (
        "Убирает привязку локального текста к песне и снова ищет доступные субтитры. Исходный файл на диске останется.",
        "Unlinks the local lyrics and looks for available lyrics again. Your original LRC file stays on disk.",
    ),
    "zero_shift": (
        "Обнуляет поправку для текущей песни. Общий сдвиг текста продолжает действовать.",
        "Resets this song’s offset to zero. The global lyric offset still applies.",
    ),
    "lyric_scale": (
        "Меняет размер шрифта в большом плеере. При увеличении длинные строки чаще переносятся и на экране помещается меньше строк.",
        "Changes lyric font size in the full player. Larger text wraps sooner and leaves room for fewer lines.",
    ),
    "lyric_spacing": (
        "Добавляет промежуток между строками в пикселях. Уменьшите его, чтобы видеть больше текста в большом плеере.",
        "Adds space between lyric lines in pixels. Reduce it to fit more lyrics in the full player.",
    ),
    "lyric_glow": (
        "Меняет яркость ореола вокруг текущей строки. При 0% свечение исчезнет, но строка останется выделена цветом.",
        "Controls the halo around the current line. At 0% the glow disappears while the line stays highlighted in color.",
    ),
    "lyric_offset": (
        "Сдвигает текст всех песен. Если слова отстают от музыки, увеличьте значение. Если опережают, уменьшите. Поправка конкретной песни добавляется отдельно.",
        "Adjusts lyrics for all songs. Raise the value if lyrics lag behind the music. Lower it if they appear too early. Each song’s own offset is added.",
    ),
    "volume_delay": (
        "Сколько миллисекунд ползунок громкости остаётся открытым после ухода курсора. 1000 мс равны одной секунде.",
        "How long the volume slider stays open after the pointer leaves it. 1,000 ms equals one second.",
    ),
    "report_bug": (
        "Открывает форму для ошибки или идеи. Перед сохранением ZIP или переходом на GitHub вы увидите всё содержимое отчёта.",
        "Open a bug report or suggestion. Review the contents before saving a ZIP or opening GitHub.",
    ),
    "open_logs": (
        "Открывает в Проводнике папку с журналами работы плеера. Они помогают найти причину ошибок.",
        "Opens the player’s log folder in File Explorer. Logs can help diagnose errors.",
    ),
    "recenter": (
        "Возвращает окно в видимую область экрана и запоминает положение. Полезно после отключения второго монитора.",
        "Moves the player back into the visible desktop area and saves its position. Useful after unplugging a monitor.",
    ),
    "reset_ink": (
        "Возвращает среднее качество чернил и исходные значения всех пяти ползунков краёв. Режим чернил остаётся включённым. Фон и другие настройки не меняются.",
        "Restores medium ink quality and the five edge sliders to their defaults. Ink edges stay on. Your background and other settings are preserved.",
    ),
    "reset": (
        "Сразу сбрасывает ползунки на всех вкладках, включая общий сдвиг текста и задержки, а также фон и кисть. Переключатели, клавиши и сохранённые профили остаются.",
        "Resets sliders across all tabs, including global timing and delays, plus the background and brush choices. Switches, shortcuts and saved profiles stay unchanged.",
    ),
    "save_button": (
        "Закрывает окно и применяет новые горячие клавиши. Остальные параметры сохраняются при изменении.",
        "Closes settings and applies new shortcuts. Other settings are saved as you change them.",
    ),
    "toggle_play": (
        "Ставит выбранный плеер на паузу или продолжает воспроизведение.",
        "Pauses or resumes playback in the selected player.",
    ),
    "next": (
        "Переключает выбранный плеер на следующую запись.",
        "Skips to the next track in the selected player.",
    ),
    "previous": (
        "Отправляет команду «Назад». Некоторые плееры сначала возвращают к началу текущей песни.",
        "Sends the Previous command. Some players restart the current track on the first press.",
    ),
    "toggle_visibility": (
        "Скрывает или возвращает виджет. Музыка продолжает играть.",
        "Hides or shows the widget while the music continues playing.",
    ),
    "toggle_clickthrough": (
        "Включает и выключает пропуск кликов. Помогает вернуть управление мышью, когда плеер перестал принимать клики.",
        "Toggles click-through. Use it to restore mouse control while the player ignores clicks.",
    ),
}

OPTIONS = {
    "render_threads": {
        "auto": (
            "По числу доступных логических процессоров, до 12 задач одновременно.",
            "Based on available logical processors, up to 12 concurrent tasks.",
        ),
        **{
            str(n): (
                f"Лимит фоновых задач отрисовки — {n}.",
                f"Maximum concurrent rendering tasks in the background — {n}.",
            )
            for n in range(1, 17)
        },
    },
    "render_fps": {
        "auto": (
            "Показывать каждый кадр, который успевает подготовить интерфейс.",
            "Show every frame the interface can prepare.",
        ),
        **{
            str(n): (
                f"До {n} кадров перехода в секунду.",
                f"Up to {n} transition frames per second.",
            )
            for n in (60, 45, 30, 24)
        },
    },
    "edge_fps": {
        "auto": (
            "Частота зависит от лимита потоков отрисовки и числа доступных логических процессоров.",
            "Based on the rendering thread limit and the number of available logical processors.",
        ),
        **{
            str(n): (
                f"Целевая частота обновления чернильных краёв — {n} кадров в секунду.",
                f"Target {n} frames per second for ink edges.",
            )
            for n in (60, 45, 30, 20, 15)
        },
    },
    "render_device": {
        "auto": (
            "При высокой детализации попробует использовать видеокарту через OpenCL. В остальных случаях или при ошибке сработает процессор.",
            "Tries the GPU via OpenCL at high detail. Uses the CPU at lower settings or if GPU rendering fails.",
        ),
        "gpu": (
            "Попробует использовать видеокарту через OpenCL при любом качестве. Если это невозможно, расчёты продолжит процессор.",
            "Tries the GPU via OpenCL at all quality levels. Falls back to the CPU if needed.",
        ),
        "cpu": (
            "Всегда рассчитывает чернила на процессоре, без OpenCL.",
            "Always renders ink on the CPU without OpenCL.",
        ),
    },
    "ink_quality": {
        "low": (
            "Крупные плавные наплывы с меньшим числом мелких капель. Самый лёгкий режим.",
            "Broad, smooth pools with fewer tiny drops. Uses the least processing power.",
        ),
        "medium": (
            "Исходный рисунок с подвижными наплывами и порами бумаги.",
            "The original pattern of moving pools and paper pores.",
        ),
        "high": (
            "Мелкая фактура бумаги и более плавные контуры капель. Требует больше ресурсов.",
            "Fine paper grain and smoother droplet outlines. Uses more processing power.",
        ),
        "ultra": (
            "Контур рисуется в тройном разрешении. Видны тонкие поры и мелкие капли. Максимальная нагрузка на процессор и память.",
            "Renders edges at 3× resolution for finer pores and droplets. Uses the most CPU and memory.",
        ),
    },
    "osd_position": {
        "tl": (
            "Разместить у верхнего левого края, как в Windows 10.",
            "Show in the upper left, like Windows 10.",
        ),
        "tr": ("Разместить вверху справа.", "Show in the upper right."),
        "bl": ("Разместить внизу слева.", "Show in the lower left."),
        "br": ("Разместить внизу справа.", "Show in the lower right."),
    },
    "language": {
        "ru": ("Переключает меню и подсказки на русский.", "Switches menus and tips to Russian."),
        "en": (
            "Переключает меню и подсказки на английский.",
            "Switches menus and tips to English.",
        ),
    },
    "priority": {
        False: (
            "Плеер следует за активным источником Windows. Если он на паузе, выбирается другое играющее приложение.",
            "Follows the active Windows media source. If it is paused, another playing app can take over.",
        ),
        True: (
            "Даёт этому приложению приоритет в авторежиме, пока оно воспроизводит музыку.",
            "Prefers this app in automatic mode while it is playing.",
        ),
    },
    "profile": {
        False: (
            "Профиль пока пуст. Выберите его и нажмите «Сохранить», чтобы запомнить текущее оформление.",
            "This slot is empty. Select it and click Save to store the current appearance.",
        ),
        True: (
            "В этом профиле есть сохранённые настройки. Выберите его и нажмите «Применить», чтобы их восстановить.",
            "This profile contains saved settings. Select it and click Apply to restore them.",
        ),
    },
    "background_style": {
        "brush": (
            "Рисует мазки и блики на чистом холсте в цветах обложки.",
            "Paints individual strokes and highlights on a clean canvas using the cover palette.",
        ),
        "aurora": (
            "Рисует широкие светящиеся полосы в оттенках обложки.",
            "Draws sweeping bands of light in colors taken from the cover.",
        ),
        "blur": (
            "Растягивает обложку на весь фон. Степень размытия меняет ползунок «Мягкость фона».",
            "Fills the background with the cover image. Use Background softness to adjust the blur.",
        ),
        "gradient": (
            "Соединяет несколько цветов обложки в плавный переход без мазков.",
            "Blends several colors from the cover into a smooth gradient.",
        ),
        "solid": (
            "Заливает фон одним приглушённым цветом обложки без свечения.",
            "Fills the background with a single muted cover color and disables the glow.",
        ),
    },
    "brush_detail": {
        "low": (
            "Оставляет крупные мазки и уменьшает число капель, точек и бликов.",
            "Keeps broad strokes and reduces droplets, dots and highlights.",
        ),
        "medium": (
            "Рисует крупные полосы краски, мелкие капли и блики.",
            "Combines broad ribbons of paint with droplets and highlights.",
        ),
        "high": (
            "Использует контуры и цвета обложки, чтобы построить отдельный рисунок для трека.",
            "Uses the cover’s contours and colors to create a painting for this track.",
        ),
    },
    "brush_power": {
        "low": (
            "Быстро открывает готовый фон несколькими широкими движениями.",
            "Reveals the finished picture in a few broad sweeps.",
        ),
        "medium": (
            "Показывает четыре слоя рисунка, от основы до бликов.",
            "Reveals the painting in four layers, from the base to the highlights.",
        ),
        "high": (
            "До семи кистей одновременно рисуют отдельные мазки, блики и капли.",
            "Up to seven brushes paint individual strokes, highlights and droplets at once.",
        ),
        "custom": (
            "Открывает ручную настройку способа отрисовки, движения кисти и мелких деталей.",
            "Opens manual controls for the painting method, brush movement and fine details.",
        ),
    },
    "brush_method": {
        "low": (
            "За один проход открывает готовый рисунок широкими полосами.",
            "Reveals the finished painting in one pass of broad strokes.",
        ),
        "medium": (
            "Кисть проходит по холсту четыре раза. Каждый проход добавляет новый слой.",
            "The brush sweeps across the canvas four times, adding one layer each time.",
        ),
        "high": (
            "Рисует каждый элемент отдельно. Число одновременных кистей можно менять от 1 до 12.",
            "Paints each element separately. You can set the number of simultaneous brushes from 1 to 12.",
        ),
    },
}

SHORTCUT_NOTE = (
    "Выберите поле и нажмите сочетание. Чтобы отключить команду, очистите поле. Изменения действуют после закрытия настроек.",
    "Press a shortcut in this field or clear it to disable it. Changes take effect when settings close.",
)


def popup(title, description):
    # A bounded text column keeps the tips readable even on wide displays.
    return (
        '<qt><table width="284" cellspacing="0" cellpadding="1">'
        f"<tr><td><b>{escape(title)}</b></td></tr>"
        f"<tr><td>{escape(description)}</td></tr></table></qt>"
    )


class SettingsHelp(QWidget):
    """Reuse one non-activating surface for all help targets in a dialog."""

    def __init__(self, dialog, language):
        flags = Qt.WindowType
        super().__init__(
            dialog,
            flags.ToolTip
            | flags.FramelessWindowHint
            | flags.WindowDoesNotAcceptFocus
            | flags.WindowTransparentForInput
            | flags.NoDropShadowWindowHint,
        )
        for attr in (
            Qt.WidgetAttribute.WA_ShowWithoutActivating,
            Qt.WidgetAttribute.WA_TranslucentBackground,
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
        ):
            self.setAttribute(attr)
        self.lang = 0 if language == "ru" else 1
        self._views = {}
        self.text = ""
        self._pending = None
        self._image = QPixmap()
        self.alpha = 0.0
        self.fade = QVariantAnimation(self)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setDuration(180)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.fade.valueChanged.connect(self._step)
        self.fade.finished.connect(self._finished)
        self.dismiss = QTimer(self)
        self.dismiss.setSingleShot(True)
        self.dismiss.timeout.connect(self.close_tip)
        dialog.installEventFilter(self)

    def _render(self, html, screen):
        # Pre-render at the destination DPI. The first visible frame already
        # has the correct text, transparent corners, dimensions and position.
        doc = QTextDocument()
        doc.setDefaultFont(self.font())
        doc.setDocumentMargin(0)
        doc.setHtml(html)
        doc.setTextWidth(284)
        size = doc.size().toSize()
        self.resize(size.width() + 30, size.height() + 22)
        ratio = screen.devicePixelRatio()
        self._image = QPixmap(self.size() * ratio)
        self._image.setDevicePixelRatio(ratio)
        self._image.fill(Qt.GlobalColor.transparent)
        with QPainter(self._image) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            accent = QColor(self.parentWidget().overlay.panel_colors()[1])
            accent.setAlpha(145)
            p.setPen(QPen(accent, 1.0))
            p.setBrush(QColor("#1b1d29"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10.0, 10.0)
            p.translate(15, 11)
            ctx = QAbstractTextDocumentLayout.PaintContext()
            ctx.palette.setColor(QPalette.ColorRole.Text, QColor("#f3f5ff"))
            doc.documentLayout().draw(p, ctx)

    def _step(self, value):
        self.alpha = float(value)
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setOpacity(self.alpha)
            p.drawPixmap(0, 0, self._image)

    def _animate(self, visible):
        direction = (
            QAbstractAnimation.Direction.Forward
            if visible
            else QAbstractAnimation.Direction.Backward
        )
        self.fade.setDirection(direction)
        if self.fade.state() != QAbstractAnimation.State.Running and self.alpha != float(visible):
            self.fade.start()

    def _finished(self):
        if self.alpha > 0:
            return
        self.hide()
        self.text = ""
        pending, self._pending = self._pending, None
        if pending and self.parentWidget().isVisible():
            self.show_tip(*pending)

    def close_tip(self):
        self.dismiss.stop()
        self._pending = None
        if self.isVisible():
            if self.alpha == 0:
                self.fade.stop()
                self._finished()
            else:
                self._animate(False)

    def show_tip(self, html, pos):
        if not html or QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            self.close_tip()
            return
        self.dismiss.stop()
        self._pending = None
        if self.isVisible() and html != self.text:
            self._pending = (html, QPoint(pos))
            self._animate(False)
            if self.alpha == 0:
                self.fade.stop()
                self._finished()
            return
        if not self.isVisible():
            screen = QApplication.screenAt(pos) or self.parentWidget().screen()
            area = screen.availableGeometry().adjusted(6, 6, -6, -6)
            self.text = html
            self._render(html, screen)
            x = max(area.left(), min(pos.x() + 12, area.right() - self.width() + 1))
            y = pos.y() + 20
            if y + self.height() > area.bottom() + 1:
                y = max(area.top(), pos.y() - self.height() - 12)
            self.move(x, y)
            self.show()
        self._animate(True)
        self.dismiss.start(14000)

    def _content(self, widget, event):
        if widget in self._views:
            index = self._views[widget].indexAt(event.pos())
            return index.data(Qt.ItemDataRole.ToolTipRole) or ""
        return widget.toolTip()

    def eventFilter(self, widget, event):
        kind = event.type()
        events = QEvent.Type
        if widget is self.parentWidget():
            if kind in (events.Hide, events.Close):
                self.dismiss.stop()
                self.fade.stop()
                self._pending = None
                self.alpha = 0.0
                self.text = ""
                self.hide()
            elif kind in (events.Move, events.Resize, events.WindowDeactivate):
                self.close_tip()
            return False
        if kind == events.ToolTip:
            # Keep Qt's normal hover delay, but suppress its separate popup.
            if widget.isVisible():
                self.show_tip(self._content(widget, event), event.globalPos())
            event.accept()
            return True
        if self.isVisible():
            if kind == events.Enter and widget.toolTip() == self.text:
                self._pending = None
                self._animate(True)
                self.dismiss.start(14000)
            elif kind == events.Leave:
                # A caption, the slider and its readout are one help target.
                self._pending = None
                self.dismiss.start(85)
            elif (
                kind in (events.Wheel, events.MouseButtonPress, events.KeyPress)
                or (
                    kind == events.Hide and (widget in self._views or widget.toolTip() == self.text)
                )
                or (
                    kind == events.MouseMove
                    and widget in self._views
                    and self._pending is None
                    and self._content(widget, event) != self.text
                )
            ):
                self.close_tip()
        return False

    def bind(self, key, title, *widgets, shortcut=False):
        description = HELP[key][self.lang]
        if shortcut:
            description += " " + SHORTCUT_NOTE[self.lang]
        html = popup(title, description)
        for widget in widgets:
            widget.installEventFilter(self)
            widget.setToolTip(html)
            widget.setToolTipDuration(14000)
            widget.setAccessibleDescription(description)

    def options(self, key, combo, value_for_row=None):
        view = combo.view()
        viewport = view.viewport()
        if viewport not in self._views:
            self._views[viewport] = view
            viewport.installEventFilter(self)
        value_for_row = value_for_row or combo.itemData
        for index in range(combo.count()):
            pair = OPTIONS[key][value_for_row(index)]
            tip = popup(combo.itemText(index), pair[self.lang])
            combo.setItemData(index, tip, Qt.ItemDataRole.ToolTipRole)
