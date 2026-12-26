"""Whole-export regression: test actual decoded audio on both sides of joins.
No external clips, speech models, API keys or music providers are used.
"""
import array,copy,hashlib,json,math,subprocess,tempfile,unittest,wave
from pathlib import Path
import cut_engine as w
RATE=48000
def pcm(path):
    samples=array.array('h');samples.frombytes(w.run('ffmpeg','-nostdin','-v','error','-i',str(path),'-map','0:a:0','-ac','1','-ar','48000','-f','s16le','-'));return samples
def similarity(x,y):
    den=math.sqrt(sum(v*v for v in x)*sum(v*v for v in y))
    return sum(a*b for a,b in zip(x,y))/den if den else 0
def qprobe(path):
    return json.loads(w.run('ffprobe','-v','error','-select_streams','a:0','-show_packets','-show_streams','-of','json',str(path)))
class SoundClock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name);cls.src=cls.root/'inputs';cls.src.mkdir()
        signal=array.array('h')
        for i in range(RATE*4):
            t=i/RATE;phase=2*math.pi*(155*t+75*t*t)
            # Smooth changing triads and short formant-like energy pulses spanning every splice.
            value=(.21*math.sin(phase)+.09*math.sin(2.3*phase)+.12*math.sin(2*math.pi*482*t))*(.42+.52*math.sin(2*math.pi*2.9*t)**2)
            signal.append(round(value*32767))
        with wave.open(str(cls.root/'reference.wav'),'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(signal.tobytes())
        mov=cls.src/'probe.mov'
        w.ff('-f','lavfi','-i','testsrc2=s=144x256:r=30:d=4','-i',cls.root/'reference.wav','-map','0:v','-map','1:a','-c:v','libx264','-threads','2','-c:a','pcm_s16le',mov)
        # Use FFmpeg's own stereo→mono conventions for a sample-accurate trusted reference.
        cls.signal=signal;cls.ranges=[(.163,1.251),(1.251,2.317),(2.317,3.498)]
        src=dict(id='probe',file=mov.name,client='north',private_edit=True,rights_reference='Original software test',allowed_uses=['organic'],sha256=w.sha(mov))
        cuts=[dict(asset='probe',**{'in':a,'out':b},sound='original',speech=True,captions=[dict(text='Synthetic cue',**{'in':0,'out':.70})],framing='fit',evidence='Original moving test chart and synthesized audio',overlay='') for a,b in cls.ranges]
        concepts=[]
        for i,kind in enumerate(('place-first','process-first','reveal-first')):
            cc=copy.deepcopy(cuts);cc[0]['overlay']='Test '+str(i+1)
            concepts.append(dict(id=kind,template=kind,story='Verify picture and heard cues',rationale='Software test only',platform_treatment='Synthetic transport',evidence_status='hypothesis',cuts=cc))
        cls.plan=dict(client='north',fixture=True,platform='instagram',usage='organic',sources=[src],revision='audible-clock-r1',concepts=concepts)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def sel(self,p):return dict(actor='fixture-reviewer',decision='select-for-private-draft',source_reference='Synthetic clock test',concept='place-first',plan_sha256=w.digest(p))
    def test_audible_contiguous_wordlike_and_music_seams(self):
        out=self.root/'r';p=copy.deepcopy(self.plan);sel=self.sel(p);dest=w.render(p,sel,self.src,out,fixture_mode=True);before=w.sha(dest/'draft.mp4')
        q=qprobe(dest/'draft.mp4');pack=q['packets'];self.assertEqual([int(b['pts'])-int(a['pts']) for a,b in zip(pack,pack[1:])],[1024]*(len(pack)-1));self.assertTrue(all(int(x['pts'])==int(x['dts']) for x in pack))
        sizes,frames=w.audio_lengths(p['concepts'][0]['cuts']);self.assertEqual(int(q['streams'][0]['duration_ts']),sum(frames)*1600)
        samples=pcm(dest/'draft.mp4');reference=self.signal[round(self.ranges[0][0]*RATE):round(self.ranges[-1][1]*RATE)]
        # AAC is lossy: correlate independent 50ms windows spanning each splice, not file hashes or peaks.
        for center in (sizes[0],sum(sizes[:2]),len(reference)-1700):
            i=center-1200;j=center+1200;self.assertGreater(similarity(reference[i:j],samples[i:j]),.98)
        self.assertEqual(dest,w.render(p,sel,self.src,out,fixture_mode=True));self.assertEqual(w.sha(dest/'draft.mp4'),before)
        p['revision']='audible-clock-r2';p['concepts'][0]['cuts'][1]['out']-=.125
        with self.assertRaises(ValueError):w.render(p,sel,self.src,out,fixture_mode=True)
        new=w.render(p,self.sel(p),self.src,out,fixture_mode=True);self.assertNotEqual(before,w.sha(new/'draft.mp4'));self.assertEqual(before,w.sha(dest/'draft.mp4'))
    def test_silent_hold_then_real_audio(self):
        p=copy.deepcopy(self.plan);p['revision']='silence-then-sound'
        b=p['concepts'][0]['cuts'][0];b.update(sound='silent',speech=False,captions=[],hold_last=.48)
        dest=w.render(p,self.sel(p),self.src,self.root/'other',fixture_mode=True);samples=pcm(dest/'draft.mp4')
        self.assertEqual(max(map(abs,samples[1000:60000])),0)
        start=round((self.ranges[0][1]-self.ranges[0][0]+.48)*RATE)
        a=round(self.ranges[1][0]*RATE);self.assertGreater(similarity(samples[start+1200:start+3800],self.signal[a+1200:a+3800]),.98)
    def test_late_camera_audio_does_not_jump_to_first_picture(self):
        f=self.src/'late.mov'
        w.ff('-f','lavfi','-i','testsrc2=s=144x256:r=30:d=4','-itsoffset','0.400','-i',self.root/'reference.wav','-map','0:v','-map','1:a','-c:v','libx264','-threads','2','-c:a','alac',f)
        p=copy.deepcopy(self.plan);p['revision']='late-camera-track';p['sources'][0].update(file=f.name,sha256=w.sha(f))
        b=p['concepts'][0]['cuts'][0];b.update({'in':.100,'out':.950})
        start=w.run('ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=start_time','-of','csv=p=0',str(f));self.assertAlmostEqual(float(start),.400,places=3)
        dest=w.render(p,self.sel(p),self.src,self.root/'offset',fixture_mode=True);samples=pcm(dest/'draft.mp4')
        self.assertLessEqual(max(map(abs,samples[1000:13300])),1)
        self.assertGreater(similarity(samples[18000:21500],self.signal[3600:7100]),.98)
    def test_declared_speech_truncated_by_short_camera_track_is_held(self):
        f=self.src/'short-audio.mov'
        w.ff('-f','lavfi','-i','color=s=144x256:r=30:d=4','-i',self.root/'reference.wav','-map','0:v','-map','1:a','-af','atrim=end_sample=24000','-c:v','libx264','-threads','2','-c:a','pcm_s16le',f)
        p=copy.deepcopy(self.plan);p['revision']='source-audio-withdrawn';p['sources'][0].update(file=f.name,sha256=w.sha(f))
        with self.assertRaisesRegex(ValueError,'incomplete spoken source'):w.render(p,self.sel(p),self.src,self.root/'partial',fixture_mode=True)
        self.assertFalse(list((self.root/'partial').glob('*/receipt.json')))
    def test_many_cuts_do_not_accumulate_rounding(self):
        cuts=[{'in':.103,'out':.8045} for _ in range(25)];sizes,frames=w.audio_lengths(cuts)
        for k in range(1,25):self.assertLessEqual(abs(sum(frames[:k])*1600-sum(sizes[:k])),800)
        self.assertTrue(0<=sum(frames)*1600-sum(sizes)<1600)
if __name__=='__main__':unittest.main()
