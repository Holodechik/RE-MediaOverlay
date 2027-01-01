from unittest.mock import patch, Mock
import lyrics as l
track=dict(artist="Тест, Друг",title="Ёлка (feat. Друг)",duration=120,karaoke=True)
row=dict(artistName="Тест",trackName="Елка",duration=120,syncedLyrics="[00:01]Раз два\n[00:04]Три четыре")
def search(url,params,timeout):
    if url.endswith("/search"):
        assert params["q"]=="Тест Елка"
        return [dict(row,trackName="Елка (Live)"),dict(row,duration=150),row]
    return None

with patch.dict(l.os.environ, {"RMP_VK_TOKEN":"", "RMP_YANDEX_TOKEN":""}),patch.object(l,"_get_json",search):
    assert l.fetch_synced_lyrics(track)["source"]=="LRCLIB Search"
    assert not l._same_record(track,"Тест","Елка (Live)",120)
    assert not l._same_record(track,"Тест","Елка",150)
    assert not l.fetch_synced_lyrics(track,lambda:True)["found"]

def vk(method, token, **params):
    if method=="audio.search":
        return dict(items=[dict(artist="Тест",title="Ёлка",duration=120,id=1,owner_id=2)])
    assert params["audio_id"]=="2_1"
    return dict(lyrics=dict(timestamps=[dict(begin=1000,line="Раз два"),dict(begin=4000,line="Три четыре")]))

with patch.dict(l.os.environ, {"RMP_VK_TOKEN":"test","RMP_YANDEX_TOKEN":""}),patch.object(l,"_get_json",return_value=None),patch.object(l,"_vk_call",vk):
    result=l.fetch_synced_lyrics(track)
    assert result["source"]=="VK Музыка" and result["synced"][1][0]==4

with patch.dict(l.os.environ, {"RMP_VK_TOKEN":"", "RMP_YANDEX_TOKEN":"test"}),patch.object(l,"_get_json",return_value=None),patch("yandex_music.Client") as client:
    c=client.return_value
    item=Mock(title="Елка",version="",duration_ms=120000,id=1)
    item.artists=[Mock()]
    item.artists[0].name="Тест"
    c.search.return_value.tracks.results=[item]
    c.tracks_lyrics.return_value.download_url="https://example.invalid"
    c.request.retrieve.return_value=row["syncedLyrics"].encode()
    assert l.fetch_synced_lyrics(track)["source"]=="Яндекс Музыка"
print("Russian providers OK")
