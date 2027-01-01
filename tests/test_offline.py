import main as m,tempfile
from pathlib import Path
from PySide6.QtTest import QTest
app=m.QApplication([])
tmp=tempfile.TemporaryDirectory()
settings=m.QSettings(str(Path(tmp.name).resolve()/"test.ini"),m.QSettings.Format.IniFormat)
m.os.environ["LOCALAPPDATA"]=tmp.name
settings.setValue("online_lyrics",False)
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
w._lyrics_cache["Пример|Исполнитель||demo|180.0"]={"synced":[(0.,"Текущая строка"),(10.,"Следующая строка")]}
data=dict(available=True,title="Пример",artist="Исполнитель",album="",app_id="demo",duration=180.,position=3.,playing=False,can_seek=True)
w.on_media_update(data)

art=m.QImage(128,128,m.QImage.Format.Format_RGB32)
art.fill(m.QColor("#255977"))
w._receive_cover(w._track_signature[:4],art)
def wait(ms):
 m.QTimer.singleShot(ms,app.quit)
 app.exec()
def snap(name):
 wait(100)
 image=w.grab()

 print(name,w.geometry(),image.toImage().pixelColor(120,12).alpha(),image.toImage().pixelColor(30,32).alpha(),flush=True)
 return image.toImage()
l=m.Qt.MouseButton.LeftButton
n=m.Qt.KeyboardModifier.NoModifier
try:
 from types import SimpleNamespace as NS
 import lyrics,time,threading
 app1=NS(source_app_user_model_id='A',get_playback_info=lambda:NS(playback_status=NS(name="PLAYING")))
 app2=NS(source_app_user_model_id='B',get_playback_info=lambda:NS(playback_status=NS(name="PLAYING")))
 manager=NS(get_current_session=lambda:app1,get_sessions=lambda:[app1,app2])
 assert m.MediaWorker._choose_session(manager,preferred='B') is app2
 assert m.MediaWorker._choose_session(manager,'A',preferred='B') is app1
 app2.get_playback_info=lambda:NS(playback_status=NS(name="PAUSED"))
 assert m.MediaWorker._choose_session(manager,preferred='B') is app1
 import concurrent.futures
 barrier=threading.Barrier(2)
 sample="[00:01.00]Test line one\n[00:04.00]Test line two"
 def fake(url,params,timeout):
    barrier.wait(timeout=1)
    if 'lrclib' in url:return dict(artistName="Test Artist",trackName="Test Title",syncedLyrics=sample)
    return {}
 lyrics._get_json=fake
 result=lyrics.fetch_synced_lyrics(dict(title="Test Title",artist="Test Artist",duration=180))
 assert result['found'] and not barrier.broken
 print('parallel, source selection ok')
 p=w.settings_panel
 assert p.language.currentData()=="en" and p.tabs[0].text()=="Player"
 for code,label in (("ru","Плеер"),("en","Player")):
    p.language.setCurrentIndex(p.language.findData(code))
    p=w.settings_panel
    assert settings.value("language")==code and p.tabs[0].text()==label
    assert w.title_label.text()==data["title"]
 w.set_visual_option("online_lyrics",False)
 data.update(can_pause=True,shuffle_enabled=True,repeat_mode=1,sources=[dict(id="demo",label="Demo")])
 w.on_media_update(data)
 p.priority.setCurrentIndex(1)
 assert w.preferred_source=='demo'
 w.open_settings()
 p.tabs[2].click()
 wait(40)
 path=Path(tmp.name)/'test.lrc'
 path.write_text(sample,encoding='utf-8')
 w._import_lrc_file(path)
 p.song_shift.setValue(1100)
 assert w._song_shift==1100 and p.revert_button.isEnabled()
 w._update_lyrics_line(3,False)
 assert w.lyrics_label._target_index==1
 orig=w._song_key
 w._library.close()
 w._library=m.LyricLibrary()
 w.on_media_update(dict(data,title="Other track"))
 assert not w._lyrics_lines and w._song_shift==0 and not p.revert_button.isEnabled()
 w.on_media_update(data)
 assert w._song_shift==1100 and w._lyrics_source=="Локальный LRC"
 w._on_lyrics_result(dict(signature=w._lyrics_signature,request_id=0,synced=[]))
 assert w._lyrics_source=="Локальный LRC"
 w.revert_lrc()
 assert w._lyrics_source!="Локальный LRC"
 print("cache, LRC, shift, stale request ok")
 events=[]
 w.worker.submit=lambda *args:events.append(args)
 menu=w._player_menu()
 actions={a.text():a for a in menu.actions()}
 print(list(actions))
 actions[m.ui_text('Перемешивание')].trigger()
 actions[m.ui_text('Повтор')].menu().actions()[2].trigger()
 assert events==[('shuffle',True),('repeat',2)], events
 actions[m.ui_text('Таймер сна')].menu().actions()[0].trigger()
 assert w._sleep_timer.isActive()
 w._sleep_timer.stop()
 w._sleep_elapsed()
 assert events[-1]==('pause_source','demo')
 art.fill(m.QColor('#486256'))
 w._receive_cover(w._track_signature[:4],art)
 p.tabs[1].click()
 p.controls['brush_width'].setValue(160)
 p.controls['brush_speed'].setValue(190)
 p.controls['brush_curve'].setValue(85)
 p._store_profile()
 p.controls['brush_width'].setValue(120)
 p.draw_brush.setChecked(False)
 p._restore_profile()
 assert w.options["brush_width"]==160 and w.options["draw_brush"]
 print('profiles ok')
 wait(900)
 p.preview.click()
 wait(340)
 assert w._drawing.state()==m.QAbstractAnimation.State.Running
 w._enter_mini()
 w._fold.setCurrentTime(w._fold.duration())
 wait(390)
 assert w.width()==378
 w._restore_idle()
 w._fold.setCurrentTime(0)
 wait(390)
 assert w.width()==680
 w.on_media_update({'available':False})
 assert not p.import_button.isEnabled()
 print('menu, timer, brush, fold OK')
finally:
 w._shutdown()
 w.hide()
 settings.sync()