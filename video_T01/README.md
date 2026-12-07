# T01 영어 이메일 첫 문장 영상 만들기

PDF 대본 「영어 이메일 첫 문장, 이것만 쓰세요 (인사·용건 표현 10개)」을 1920×1080 영상으로 만드는 스크립트입니다.
한능검 앱과는 따로 보관하는 작업 폴더입니다.

- `script_data.py`: 대본(내레이션·예문·흔한 실수·요약)
- `build.py`: 슬라이드 그리기 → Google Cloud TTS 음성 합성 → ffmpeg로 MP4 만들기

## 실행

```bash
pip install pillow
python3 build.py --preview   # 음성 없이 예상 길이로 미리보기
python3 build.py             # 음성 포함 최종본 (Google Cloud TTS 키 필요)
```

결과는 `out/` 폴더에 생깁니다: MP4, `narration.wav`, `subtitles.srt`, `thumbnail.png`.

- 필요한 것: ffmpeg, 한글 폰트(Noto Sans CJK KR)
- 음성: 기본은 여성 목소리입니다(`ko-KR-Chirp3-HD-Aoede`, `en-US-Chirp3-HD-Aoede`). 환경 변수 `VOICE_KO`, `VOICE_EN`, `TTS_RATE`로 바꿀 수 있습니다.
- API 키는 코드에 넣지 않습니다. 클라우드 환경의 Network secrets에 `texttospeech.googleapis.com` 호스트, `X-Goog-Api-Key` 헤더로 등록합니다.

## 외부 음성 파일로 만들기 (API 키 없이)

1. `narration_script.txt`를 열어 장별로 음성을 만듭니다. 클로바더빙·타입캐스트 같은 서비스를 쓰거나 직접 녹음해도 됩니다.
   - 파일 12개: `00.mp3`(오프닝), `01.mp3`~`10.mp3`(표현), `11.mp3`(마무리). wav·m4a도 됩니다.
   - 한 줄이 한 문장입니다. 문장 사이에는 **0.5초 이상** 쉬어 주세요. 이 쉼을 기준으로 잘라 장면에 맞춥니다.
   - 줄 순서와 개수를 바꾸지 마세요. `[EN]` 줄은 영어 예문입니다.
2. 파일들을 한 폴더에 모아 실행합니다.

```bash
python3 build.py --audio-dir 음성폴더
```

- 대본을 고친 뒤 `narration_script.txt`를 다시 만들려면 `python3 build.py --script-only`를 실행합니다.
- 쉼 길이만으로 자르면 문장 안의 쉼 때문에 어긋날 수 있습니다. 음성 인식 모델(SenseVoice)을 받아 두고
  `ASR_MODEL_DIR=모델폴더 python3 build.py --audio-dir 음성폴더`로 실행하면, 받아 적은 글자를 대본과 맞춰 문장 위치를 찾습니다(`align.py`).
  - 모델: https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17.tar.bz2
  - 필요한 패키지: `pip install "sherpa-onnx<1.13" numpy`
- "확인 필요" 또는 "길이가 어긋나 보입니다"가 나온 문장은 영상에서 싱크를 확인해 주세요.
- 음성 서비스가 문장을 두 번 읽은 곳이 있으면 그 구간을 먼저 잘라 내야 합니다(예: `ffmpeg -i 08.mp3 -af "aselect='not(between(t,29.6,37.0))',asetpts=N/SR/TB" 08.wav`).
