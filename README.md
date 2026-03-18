# loop_viewer

`EnergyPlus`의 `.bnd` 파일을 읽어서 HVAC loop 정보를 추출하고, 이를 요약/JSON/HTML 형태로 출력하는 Python 도구입니다.

이 저장소의 핵심 목표는 다음 두 가지입니다.

1. `.bnd`에서 loop 정보를 읽어오는 부분을 재사용 가능한 라이브러리로 제공
2. 그 결과를 사람이 읽기 쉬운 형태로 보여주는 CLI/HTML 출력 제공

중요:

- 이 프로젝트는 `EnergyPlus/` 폴더나 `tmp/` 폴더에 런타임 의존하지 않습니다.
- 실행에 필요한 것은 `.bnd` 파일 경로 하나뿐입니다.
- `EnergyPlus/src/HVAC-Diagram/HVAC-Diagram-Main.f90`는 구현 참고용이며, import 하거나 실행하지 않습니다.

## 설치

Python 3.10 이상이 필요합니다.

프로젝트 루트에서:

```powershell
pip install -e .
```

개발 설치 없이 바로 실행만 하려면:

```powershell
$env:PYTHONPATH='src'
python -m loop_viewer --help
```

## 기본 사용법

### 1. 요약 출력

```powershell
loop-viewer path\to\model.bnd --format summary
```

또는:

```powershell
python -m loop_viewer path\to\model.bnd --format summary
```

출력 예시:

```text
BND: path\to\model.bnd
Loops: 12
Components: 180
Connections: 240
Unassigned: 17
```

### 2. JSON 출력

```powershell
loop-viewer path\to\model.bnd --format json --output loops.json
```

이 형식은 다른 툴이나 후속 renderer에서 사용하기 좋습니다.

### 3. HTML 출력

```powershell
loop-viewer path\to\model.bnd --format html --output loops.html
```

제목을 바꾸려면:

```powershell
loop-viewer path\to\model.bnd --format html --output loops.html --title "Hospital Loops"
```

## CLI 옵션

```text
loop-viewer <bnd_path> [--format summary|json|html] [--output PATH] [--title TITLE]
```

- `bnd_path`
  - 입력 `.bnd` 파일 경로
- `--format`
  - `summary`: 콘솔용 텍스트 요약
  - `json`: 후처리용 구조화 데이터
  - `html`: loop 중심 브라우저 뷰
- `--output`
  - 출력 파일 경로
  - 지정하지 않으면 표준 출력으로 보냄
- `--title`
  - HTML 문서 제목

## 라이브러리 사용법

렌더링과 무관한 core 기능은 라이브러리로 분리되어 있습니다.

```python
from loop_viewer import parse_bnd, build_loop_collection, render_html

bnd = parse_bnd("model.bnd")
loop_collection = build_loop_collection(bnd)

print(len(loop_collection.loops))

html = render_html(loop_collection, title="Loop Viewer")
```

파일 경로에서 바로 로드하려면:

```python
from loop_viewer import load_loop_collection

loop_collection = load_loop_collection("model.bnd")
```

## 패키지 구조

```text
src/loop_viewer/
  __init__.py
  __main__.py
  cli.py
  graph.py
  html.py
  models.py
  parser.py
tests/
  test_loop_viewer.py
```

- `parser.py`
  - `.bnd` 레코드를 읽어 `BndData`로 변환
- `graph.py`
  - node/connection을 해석해 component, connection, loop를 구성
- `html.py`
  - `LoopCollection`을 HTML로 렌더링
- `cli.py`
  - 사용자 실행 진입점

## 테스트

루트에서:

```powershell
$env:PYTHONPATH='src'
python -m unittest discover -s tests -v
```

테스트는 저장소 내부의 `EnergyPlus/`나 `tmp/`를 사용하지 않는 자체 fixture 기반입니다.

## 현재 상태와 한계

- `HVAC-Diagram`의 핵심 loop 추출 로직을 참고해서 구현했습니다.
- 현재 목적은 “큰 SVG를 대체할 loop 중심 탐색 정보” 제공입니다.
- SVG의 정밀한 배치 좌표, 선 routing, 박스 위치 계산은 구현하지 않았습니다.
- branch/splitter/mixer의 시각적 표현은 아직 단순합니다.

기술적인 세부 내용은 [TECH.md](./TECH.md)를 참고하면 됩니다.
