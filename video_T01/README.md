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
