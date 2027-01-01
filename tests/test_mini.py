import main as m,tempfile
from pathlib import Path
from unittest.mock import patch

app=m.QApplication([])
tmp=tempfile.TemporaryDirectory()
settings=m.QSettings(str(Path(tmp.name).resolve()/"test.ini"),m.QSettings.Format.IniFormat)
m.os.environ["LOCALAPPDATA"]=tmp.name
m.QSettings=lambda *a:settings
m.MediaWorker.start=m.AudioWorker.start=lambda self:None
m.QSystemTrayIcon.show=lambda self:None
m.Overlay._apply_click_through=m.Overlay._register_hotkeys=m.Overlay._read_autostart_state=lambda self:False
w=m.Overlay()
w.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.settings_panel.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.show()
w.auto_hide_timer.stop()
w.move(320,210)
w.resize(680,210)
settings.setValue('online_lyrics',False)
w.set_visual_option("online_lyrics",False)
try:
    settings.setValue("github_url","https://github.com/example/example")
    assert not hasattr(w.settings_panel,"github_url")
    assert not w.project_btn.testAttribute(m.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    with patch.object(m.QDesktopServices, "openUrl", return_value=True) as open_url:
        w.project_btn.click()
        open_url.assert_called_once_with(m.QUrl("https://github.com/Holodechik/RE-MediaOverlay"))
    with patch.object(m, "PROJECT_URL", ""):
        inactive = m.ProjectButton(w)
        assert inactive.testAttribute(m.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        inactive.deleteLater()
    w.position_timer.stop()
    w.idle_timer.stop()
    line="Длинная строка для проверки переноса "*4+"слово"
    rows=[(1.,line),(5.,"Строка вторая")]
    timing={"1000":{"text":line,"words":[(1.,0,7),(2.,len(line)-5,len(line))]}}
    w._lyrics_cache["Пример|Автор||demo|120.0"]={"timing":timing,"synced":rows}
    w.on_media_update(dict(available=True,title="Пример",artist="Автор",album="",app_id="demo",duration=120.,position=1.,playing=False))
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    app.processEvents()
    w._update_lyrics_line(1.2)
    assert w.mini_lyrics.word==(0,0,7)
    before=w.mini_lyrics.grab().toImage()
    w._update_lyrics_line(2.2)
    assert w.mini_lyrics.word==(0,len(line)-5,len(line))
    assert before!=w.mini_lyrics.grab().toImage()
    w._update_lyrics_line(5.2)
    assert not w.mini_lyrics.word
    w.options["karaoke"]=False
    w._update_lyrics_line(1.2)
    assert not w.mini_lyrics.word
    print("Mini karaoke OK")
finally:
    w._shutdown()
    w.hide()
