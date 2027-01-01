import time,lyrics
track=dict(artist='Artist',title='Example',duration=90,karaoke=True)
def fake(url,params,timeout):
 if 'lrclib' in url:
    return {"artistName":"Artist","trackName":"Example","syncedLyrics":"[00:02.00]Test line one\n[00:06.00]Test line two"}
 if '/qq/' in url:
    time.sleep(.39)
    return dict(lyrics='[2000,3000]Test (2000,500)line (2500,500)one(3000,500)[6000,3000]Test (6000,500)line (6500,500)two(7000,500)')
 return {}
lyrics._get_json=fake
partial=[]
v=lyrics.fetch_synced_lyrics(track,preview=partial.append)
assert partial[0]["source"]=="LRCLIB" and v["source"]=="QQ Music" and lyrics.has_word_timing(v["timing"])
assert lyrics.fetch_synced_lyrics(dict(track,upgrade=True))["source"]=="QQ Music"
def ttml(url,params,timeout):
 if url.endswith("/getLyrics") and "/qq/" not in url:
    return dict(ttml='<tt><p begin="2s"><span begin="2s">One </span><span begin="2.8s">two</span></p><p begin="5s">Three four</p></tt>')
 return {}
lyrics._get_json=ttml
v=lyrics.fetch_synced_lyrics(track)
print(v["source"], v["timing"])
assert lyrics.has_word_timing(v["timing"])
assert not lyrics.has_word_timing({'1':{'words':[(0,1,2),(0,3,4)]}})
print("OK")