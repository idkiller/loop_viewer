# TECH

이 문서는 `loop_viewer`가 `.bnd` 파일에서 loop 정보를 어떤 방식으로 추출하는지 정리한 기술 문서입니다.

참고 기준은 `EnergyPlus/src/HVAC-Diagram/HVAC-Diagram-Main.f90` 이며, 목표는 SVG 생성기를 그대로 복제하는 것이 아니라, loop 단위 탐색에 필요한 의미 정보를 재구성하는 것입니다.

## 목표

기존 `HVAC-Diagram`은 `.bnd`를 읽어 거대한 SVG를 만듭니다. 이 프로젝트는 같은 입력을 사용하되 다음처럼 단순화합니다.

1. 화면 좌표 계산은 하지 않음
2. loop, component, connection을 추출하는 의미 계층만 유지
3. renderer는 HTML 또는 다른 출력기로 교체 가능하게 분리

즉, 핵심은 다음 파이프라인입니다.

```text
BND text
-> parsed records
-> normalized node connections
-> component graph
-> loop origins
-> per-loop subgraphs
-> summary / JSON / HTML
```

## 구현 모듈

### `parser.py`

`.bnd`를 line-by-line으로 읽고 필요한 레코드만 파싱합니다.

현재 읽는 레코드는 아래와 같습니다.

- `Node`
- `Non-Parent Node Connection`
- `Parent Node Connection`
- `AirLoop Return Connections`
- `AirLoop Supply Connections`
- `Plant Loop Supply Connection`
- `Plant Loop Return Connection`
- `Condenser Loop Supply Connection`
- `Condenser Loop Return Connection`
- `Controlled Zone Inlet`
- `Controlled Zone Exhaust`

이 집합은 `HVAC-Diagram-Main.f90`의 BND reader가 실질적으로 loop 해석에 사용하는 핵심 입력과 대응합니다.

파싱 결과는 `BndData`로 저장됩니다.

## 데이터 모델

### `NodeRecord`

노드 번호와 노드 이름을 저장합니다.

- `number`
- `name`
- `fluid_type`
- `reference_count`

추가로 loop origin 판별을 위해 다음 상태를 둡니다.

- `is_eliminated`
- `may_use_as_origin`

### `NodeConnection`

장치와 노드의 연결을 나타냅니다.

- `is_parent`
- `node_name`
- `object_type`
- `object_name`
- `connection_type`
- `fluid_stream`
- `node_number`
- `connection_type_num`

그리고 내부 처리용 상태:

- `is_outlet`
- `is_examined`
- `component_id`
- `is_matched_exhaust`
- `source`

### `Component`

렌더링 이전의 의미 단위입니다. `HVAC-Diagram`의 `Box`에 대응하지만 좌표는 없습니다.

현재 컴포넌트의 유일성 기준은:

```text
(object_name, object_type, fluid_stream)
```

이 기준은 `HVAC-Diagram`의 `ObjectsToBoxes`와 동일한 방향입니다.

### `Connection`

같은 node를 공유하는 outlet -> inlet 관계를 edge로 만든 것입니다.

### `Loop`

origin에서 시작해 도달 가능한 component / connection 묶음입니다.

## 처리 단계

## 1. NodeConnection hydrate

파싱 직후의 `NodeConnection`은 문자열 정보만 가집니다.

이 단계에서:

- `node_name -> node_number` 매핑
- `connection_type -> ConnectType enum` 변환

을 수행합니다.

이는 Fortran의 `LookupNodeNumber`, `LookupConnectType`에 대응합니다.

## 2. Zone synthetic connection 생성

이 부분이 중요합니다.

`.bnd` 원본만 그대로 보면 zone 내부 흐름이 loop graph에서 잘 이어지지 않는 경우가 있습니다. `HVAC-Diagram`도 이 문제를 보완하기 위해 zone 관련 synthetic node connection을 추가합니다.

이 프로젝트도 같은 방향을 따릅니다.

### 2-1. Air loop -> zone 연결

기준:

- `Non-Parent Node Connection` 중 `ZoneReturn`
- `Controlled Zone Inlet`
- `Non-Parent Node Connection` 중 `ZoneInlet`

처리:

1. `ZoneReturn`을 가진 zone을 찾음
2. 같은 zone 이름의 `Controlled Zone Inlet`를 찾음
3. `Supply Air Inlet Node Name`에 해당하는 `ZoneInlet` connection을 찾음
4. 그 둘 사이를 `Outlet` / `Inlet` synthetic connection 두 개로 복구

이로 인해 air loop가 zone을 관통하는 흐름으로 해석됩니다.

### 2-2. Zone equipment 연결

기준:

- `Non-Parent Node Connection` 중 `ZoneExhaust`
- `Parent Node Connection` 중 장비 `Inlet`
- 같은 장비/같은 fluid stream의 `Parent Node Connection` `Outlet`

처리:

1. zone exhaust node를 흡입하는 parent equipment inlet을 찾음
2. 같은 장비의 outlet을 찾음
3. 중복되지 않는 경우 synthetic `Outlet` / `Inlet` connection을 생성

이 단계는 zone equipment를 별도 loop origin으로 볼 수 있게 해 줍니다.

## 3. Component 생성

`Non-Parent Node Connection`만 사용해서 component를 만듭니다.

이유:

- parent connection은 장비 내부/부모-자식 관계 추적에 사용되지만
- 최종 loop view의 주된 노드는 non-parent object 조합이기 때문입니다

유일성 기준:

```text
(object_name, object_type, fluid_stream)
```

각 `NodeConnection`은 이 단계에서 `component_id`를 갖게 됩니다.

## 4. Node classification

모든 node connection이 edge 생성에 쓰이지는 않습니다.

현재 분류는 Fortran과 유사하게 다음과 같습니다.

### outlet으로 취급

- `Outlet`
- `ReliefAir`
- `OutsideAir`

### inlet으로 취급

- `Inlet`

### 직접 edge 생성에는 쓰지 않음

- `ZoneInlet`
- `ZoneReturn`
- `ZoneExhaust`
- `Setpoint`
- `Internal`
- `ZoneNode`
- `Sensor`
- `Actuator`

단, zone 관련 항목은 앞 단계에서 synthetic connection 생성에 사용됩니다.

## 5. Loop alias node 처리

air loop와 plant/condenser loop는 supply/demand 경계에서 서로 다른 node 이름을 alias로 묶어야 전체 흐름이 이어집니다.

### air loop alias

`AirLoop * Connections`에서:

```text
zone equipment node -> air loop node
```

로 치환합니다.

### plant/condenser alias

`Plant/Condenser Loop * Connection`에서:

```text
inlet node -> outlet node
```

로 치환합니다.

이 단계는 `HVAC-Diagram`의 `CheckLoopConnections`와 같은 역할을 합니다.

효과는 다음과 같습니다.

1. 그래프가 루프 경계에서 끊기지 않음
2. 하나의 loop로 추적 가능
3. HTML에서 공급/수요 경계를 넘는 흐름이 이어져 보임

## 6. Edge 생성

이 단계는 매우 단순합니다.

규칙:

1. examined outlet을 하나 고름
2. 같은 `node_number`를 쓰는 examined inlet을 찾음
3. `from_component -> to_component` edge 생성

중복은 아래 키로 제거합니다.

```text
(from_component_id, to_component_id, node_number)
```

이 방식은 `HVAC-Diagram`의 `NodeToConnect`를 의미적으로 단순화한 버전입니다.

## 7. Loop origin 찾기

loop 분해의 시작점입니다.

### air loop origin

`AirLoop Return Connections`의 `Air Loop Return Node`에 해당하는 inlet component를 찾습니다.

### plant/condenser origin

`Plant/Condenser Loop Return Connection`의 `Outlet Node`에 해당하는 inlet component를 찾습니다.

### zone origin

`Controlled Zone Exhaust`의 exhaust node에 해당하는 inlet component를 찾습니다.

단, zone equipment를 찾지 못해 `may_use_as_origin = False` 처리된 node는 건너뜁니다.

이 기준은 `FindSubdiagramOrigins`와 같은 방향입니다.

## 8. Loop subgraph 추출

origin component에서 시작해 BFS를 수행합니다.

수집 대상:

- 도달 가능한 component
- 그 과정에서 밟은 connection

이 결과가 `Loop` 객체 하나가 됩니다.

현재는 좌표 기반 배치가 없으므로:

- 어떤 브랜치가 좌/우/상/하에 그려져야 하는지 계산하지 않고
- 단순 연결 가능한 의미 subgraph만 유지합니다

## 현재 HTML renderer가 사용하는 정보

`html.py`는 `LoopCollection`만 입력으로 받습니다.

즉 renderer는 아래 구현 세부를 몰라도 됩니다.

- `.bnd` 파싱 방식
- alias node 처리 방식
- zone synthetic connection 생성 방식

이는 renderer와 추출 로직을 분리하기 위한 의도적인 구조입니다.

## 현재 구현의 의도적 단순화

다음은 아직 구현하지 않았거나 단순화한 부분입니다.

### 1. geometry/layout 미구현

구현 안 한 것:

- box 좌표
- connector routing
- bridge line
- splitter/mixer의 시각적 배치

이건 SVG 대체가 목적이 아니라 loop 읽기용 HTML이 목적이기 때문입니다.

### 2. branch semantics 미정교화

현재 branch는 “연결 그래프” 수준에서만 표현됩니다.

향후 개선 가능 항목:

- splitter/mixer 식별
- branch tree 명시화
- supply/demand section 구분
- zone attachment section 분리

### 3. 일부 `.bnd` 레코드 미사용

현재 구현은 loop 추출에 필요한 최소 핵심 레코드만 사용합니다.

사용하지 않는 예:

- branch list
- connector node detail
- supply/return path detail
- component set

필요해지면 추후 추가할 수 있습니다.

## 다른 renderer를 붙이기 쉬운 이유

현재 core는 다음 타입을 안정된 출력으로 제공합니다.

- `BndData`
- `LoopCollection`
- `Loop`
- `Component`
- `Connection`

따라서 같은 core 위에 아래를 쉽게 붙일 수 있습니다.

1. HTML renderer
2. JSON API
3. 터미널 TUI
4. React 프론트엔드
5. Mermaid / Cytoscape / D3 변환기

## 향후 개선 제안

우선순위 기준 추천:

1. branch/splitter/mixer 명시적 모델 추가
2. zone loop와 air/plant loop 간 cross-link 정보 추가
3. unassigned component 분석 리포트 추가
4. HTML 필터링/검색 강화
5. loop kind별 specialized summary 추가

## 요약

현재 구현은 `HVAC-Diagram`의 핵심 의미 해석을 따라가되, 아래처럼 목적에 맞게 단순화한 것입니다.

```text
Fortran SVG generator
-> 박스 위치 + 선 그리기 + 대형 도면

loop_viewer
-> loop 추출 + component/connection graph + 읽기 쉬운 HTML/JSON
```

즉, “좌표 기반 다이어그램”이 아니라 “loop 중심 구조 뷰어”를 만들기 위한 기술적 재구성이라고 보면 됩니다.
