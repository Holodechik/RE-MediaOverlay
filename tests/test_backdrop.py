import main as m,tempfile
from pathlib import Path
app=m.QApplication([])
tmp=tempfile.TemporaryDirectory()
settings=m.QSettings(str(Path(tmp.name).resolve()/"test.ini"),m.QSettings.Format.IniFormat)
m.os.environ["LOCALAPPDATA"]=tmp.name
m.QSettings=lambda *a:settings
m.MediaWorker.start=m.AudioWorker.start=lambda self:None
m.QSystemTrayIcon.show=lambda self:None
m.Overlay._apply_click_through=m.Overlay._register_hotkeys=m.Overlay._read_autostart_state=lambda self:False
settings.setValue("online_lyrics",False)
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
def back():
    img=m.QImage(w.size(),m.QImage.Format.Format_ARGB32)
    img.fill(m.Qt.GlobalColor.transparent)
    with m.QPainter(img) as p:
        w._paint_backdrop(p,w.rect().adjusted(0,0,-1,-1))
    return img
def pause():
    if w._drawing.state()==m.QAbstractAnimation.State.Running:
        w._drawing.pause()
try:
 wait(900)
 w.position_timer.stop()
 w._finish_drawing()
 assert not w._backdrop.isNull()
 for mini in [False,True]:
    if mini:
        w._enter_mini()
        w._fold.setCurrentTime(w._fold.duration())
        wait(450)
    before=back()
    w.on_media_update(dict(data,title="Second "+str(mini)))
    assert back()==before
    wait(2050)
    assert w._cover_pixmap.isNull() and back()==before
    new=art.copy()
    new.fill(m.QColor("#db5437" if not mini else "#9925aa"))
    w._receive_cover(w._track_signature[:4],new)
    w._backdrop_rebuild_timer.stop()
    assert before==back()
    layers=(new,new,new,new)
    w._set_backdrop(layers)
    pause()
    first=back()
    w._drawing.setCurrentTime(w._drawing.duration()//2)
    mid=back()
    diff=0
    total=0
    for x in range(10,w.width()-10,10):
        for y in range(10,w.height()-10,10):
            total+=1
            if mid.pixelColor(x,y)!=first.pixelColor(x,y):diff+=1
    print('mini',mini,'painted fraction',round(diff/total,3))
    assert .1<diff/total<.9
    stale=w._art_generation
    w.on_media_update(dict(data,title="Third "+str(mini)))
    w._accept_backdrop(stale,layers)
    assert back()==mid
    w.on_media_update(dict(available=False))
    assert back()==mid
    w.on_media_update(dict(data,title="Fourth "+str(mini)))
    warm=art.copy()
    warm.fill(m.QColor("#086a44" if not mini else "#1984d0"))
    spec,_=w._background_spec(w._art_id(warm))
    w._remember_backdrop(spec,(warm,)*4)
    w._receive_cover(w._track_signature[:4],warm)
    pause()
    assert back()==mid
    w._finish_drawing()
    assert back()!=mid
 w._restore_idle()
 w._fold.setCurrentTime(0)
 wait(440)
 w.set_lyrics_enabled(False)
 def bounds(widget):
    return m.QRect(widget.mapTo(w, m.QPoint()), widget.size())
 for x, y in [(632,254), (560,196), (680,210), (820,480), (632,260), (632,259)]:
    w.resize(x,y)
    wait(150)
    boxes = list(map(bounds, (w.header_widget, w.cover, w.title_label, w.artist_label, w.play_btn)))
    assert all(upper.bottom() < lower.top() for upper, lower in zip(boxes, boxes[1:]))
    assert all(abs(box.center().x() - w.rect().center().x()) < 2 for box in boxes)
    assert w.childAt(boxes[-1].center()) is w.play_btn and w.volume_widget.isVisible()
 print("PASS")
finally:
 w._shutdown()
 w.hide()
 settings.sync()