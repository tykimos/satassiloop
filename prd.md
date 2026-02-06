# PRD: 위성정보 기반 AI 에이전트 워크플로우 엔진 - Skill & Plugin 구현 계획

**Version:** 1.1
**Date:** 2026-02-07
**Based on:** 워크플로우_시나리오_정의서_v1.docx (박강현, 2026-02-05)
**Changelog:** v1.1 - workflow-engine 내부 모듈 분리, Plugin/Skill 역할 구분 명확화

---

## 1. 개요

위성 영상 분석을 위한 AI 에이전트 워크플로우 엔진을 Claude Code의 Skill/Plugin 아키텍처 위에 구현한다. 사용자가 자연어로 위성 분석 요청을 하면, 워크플로우 엔진이 요청을 해석하고 적절한 알고리즘 파이프라인을 구성·실행·보고하는 것이 목표이다.

### 1.1 Plugin과 Skill의 역할 구분

| 구분 | Plugin | Skill |
|------|--------|-------|
| **성격** | 항상 로드되어 있는 상주 인프라 | 호출 시 실행되는 개별 도구 |
| **생명주기** | 시스템 부팅 시 초기화, 종료 시까지 유지 | 워크플로우 스텝에서 호출 → 실행 → 결과 반환 |
| **의존 방향** | Skill들이 Plugin에 의존 | Plugin을 통해 간접 호출됨 |
| **예시** | workflow-engine, algorithm-registry, data-io | ship-detection-optical, cloud-segmentation |
| **상태** | 실행 상태, 레지스트리 등을 메모리에 유지 | 무상태 (입력 → 출력) |

### 1.2 시나리오 요약 (총 8개)

| # | 시나리오 | 핵심 기능 | 우선순위 |
|---|---------|----------|---------|
| 2.1 | 표류 선박 탐지 | 선박탐지 + 정적데이터 매칭 | P0 |
| 2.2 | 구름 분석 실패 → SAR 전환 | 구름 측정 → 조건 분기 → 센서 전환 | P0 |
| 2.3 | 해양 환경 복합 분석 | 질의 분해 + 병렬 실행 + 결과 통합 | P0 |
| 2.4 | 구름 비율 기반 조건 분기 | 조건부 실행 (threshold 기반) | P0 |
| 2.5 | 다중 분석 (건물 + 도로) | 병렬 실행 + GeoJSON Merge | P1 |
| 2.6 | Zero-shot 탐지 | 사전정의 모델 없을 때 fallback | P1 |
| 2.7 | 벼 재배 필지 시계열 모니터링 | 다단계 파이프라인 + 시계열 분석 | P1 |
| 2.8 | PyQGIS 에이전트 | 동적 GIS 도구 선택 (TBD) | P2 |

---

## 2. 시스템 아키텍처

```
┌──────────────────────────────────────────────────────────────┐
│                     사용자 (자연어 질의)                        │
└─────────────────────────┬────────────────────────────────────┘
                          ▼
┌──────────────────────────────────────────────────────────────┐
│               [Skill] query-parser                            │
│          자연어 질의 해석 → 워크플로우 선택/구성                  │
└─────────────────────────┬────────────────────────────────────┘
                          ▼
┌──────────────────────────────────────────────────────────────┐
│          [Plugin] workflow-engine (단일 플러그인, 내부 모듈화)   │
│                                                               │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ parser.py          │ YAML → DAG 변환                     │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ variable.py        │ $변수 참조 해석 및 스텝간 데이터 바인딩 │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ executor.py        │ 순차/병렬 실행 제어 (asyncio)         │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ condition.py       │ 조건 분기 평가 (threshold, operator)  │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ error_handler.py   │ fallback/retry/partial/notify        │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ models.py          │ Workflow, Step, Result 타입 정의      │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                               │
│  engine.py (Facade) ─ 위 모듈을 조합하여 단일 진입점 제공       │
└─────────────────────────┬────────────────────────────────────┘
                          ▼
┌──────────────────────────────────────────────────────────────┐
│                [Plugin] algorithm-registry                     │
│           알고리즘 레지스트리 (등록/검색/호출)                    │
└─────────────────────────┬────────────────────────────────────┘
                          ▼
┌──────────────────────────────────────────────────────────────┐
│  [Plugin] data-io                                             │
│  공간 데이터 I/O (GeoTIFF, GeoJSON, SHP, CRS 변환)            │
└─────────────────────────┬────────────────────────────────────┘
                          ▼
┌──────────────────────────────────────────────────────────────┐
│                    Algorithm Skills (개별)                      │
│                                                               │
│  ┌─────────────┐ ┌─────────────┐ ┌───────────────────────┐  │
│  │ 탐지 Skills   │ │ 분할 Skills   │ │ 지수/통계 Skills       │  │
│  │ (Detection)  │ │(Segmentation)│ │  (Index/Stats)        │  │
│  ├─────────────┤ ├─────────────┤ ├───────────────────────┤  │
│  │ ship-detect  │ │ cloud-seg    │ │ ndvi-calc             │  │
│  │ (optical)    │ │ (U-Net)      │ │ ndwi-calc             │  │
│  │ ship-detect  │ │ land-cover   │ │ zonal-stats           │  │
│  │ (SAR)        │ │ (SegFormer)  │ │                       │  │
│  │ aquafarm-det │ │ building-seg │ │                       │  │
│  │ (optical)    │ │ (U-Net)      │ │                       │  │
│  │ aquafarm-det │ │ road-seg     │ │                       │  │
│  │ (SAR)        │ │ (U-Net)      │ │                       │  │
│  │ zeroshot-det │ │ water-seg    │ │                       │  │
│  │ (SAM3)       │ │ (NDWI/U-Net) │ │                       │  │
│  └─────────────┘ └─────────────┘ └───────────────────────┘  │
│                                                               │
│  ┌─────────────────────┐ ┌─────────────────────────────────┐ │
│  │ GIS 처리 Skills       │ │ 유틸리티 Skills                   │ │
│  │ (Spatial Ops)        │ │ (Utility)                       │ │
│  ├─────────────────────┤ ├─────────────────────────────────┤ │
│  │ spatial-intersect    │ │ geojson-merge                   │ │
│  │ raster-mask          │ │ report-generator                │ │
│  │ pyqgis-agent         │ │ data-matcher                    │ │
│  └─────────────────────┘ └─────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
```

---

## 3. Plugin 설계

### 3.1 `workflow-engine` Plugin (핵심)

워크플로우 DAG(Directed Acyclic Graph)를 정의하고 실행하는 **단일 플러그인**이다.
내부적으로 모듈을 분리하여 책임을 명확히 하되, 외부에는 하나의 Facade(`engine.py`)로 노출한다.

#### 3.1.1 왜 단일 플러그인인가

현재 정의서의 8개 시나리오 범위에서는 다음 이유로 단일 플러그인이 적합하다:
- 조건 평가가 단순한 threshold 비교 수준 (`<`, `>=`, `==`)
- 워크플로우 정의가 사전정의 8개로 고정적
- 개발 초기 단계에서 빠른 프로토타이핑이 우선

단, 내부 모듈을 명확히 분리해두어 향후 필요 시 독립 플러그인으로 승격 가능하게 한다.

#### 3.1.2 내부 모듈 구조

| 모듈 | 파일 | 책임 | 향후 분리 가능 |
|------|------|------|-------------|
| **Parser** | `parser.py` | YAML/JSON → DAG 구조 변환 | 워크플로우 동적 생성 시 |
| **Variable Binder** | `variable.py` | `$step.output` 참조 해석, 스텝 간 데이터 전달 | - |
| **Executor** | `executor.py` | 순차/병렬 실행 스케줄링 (asyncio) | 분산 실행 필요 시 |
| **Condition Evaluator** | `condition.py` | 조건식 파싱 + 평가 (`<`, `>=`, `==`, `&&`, `\|\|`) | 복합 조건/함수 호출 추가 시 |
| **Error Handler** | `error_handler.py` | fallback, retry, partial result, notify | - |
| **Models** | `models.py` | Workflow, Step, WorkflowResult 등 타입 정의 | - |
| **Facade** | `engine.py` | 위 모듈을 조합한 단일 진입점 | - |

#### 3.1.3 실행 흐름 (내부 모듈 간)

```
engine.py (진입점)
  │
  ├─ parser.py: YAML 로드 → Workflow 객체 생성
  │
  ├─ executor.py: 스텝 순회 시작
  │     │
  │     ├─ variable.py: 현재 스텝의 $inputs 참조를 실제 값으로 치환
  │     │
  │     ├─ 스텝 타입 판별:
  │     │   ├─ type: "skill"     → algorithm-registry 통해 Skill 호출
  │     │   ├─ type: "condition" → condition.py에서 표현식 평가
  │     │   │                      → on_true / on_false 분기 실행
  │     │   ├─ type: "parallel"  → asyncio.gather()로 병렬 실행
  │     │   └─ type: "loop"      → 시계열 등 반복 실행
  │     │
  │     └─ 스텝 실패 시 → error_handler.py
  │           ├─ fallback chain 실행
  │           ├─ retry (max_retries 이내)
  │           ├─ partial result 수집
  │           └─ 또는 notify (사용자 알림)
  │
  └─ WorkflowResult 반환 (outputs, logs, errors)
```

#### 3.1.4 분리 판단 기준 (향후 확장 시)

다음 조건이 발생하면 내부 모듈을 독립 플러그인으로 분리한다:

| 조건 | 분리 대상 | 분리 후 플러그인명 |
|------|----------|----------------|
| 사용자가 UI에서 워크플로우를 직접 편집 | Parser | `workflow-designer` |
| 조건식에 함수 호출, 중첩 조건, ML 기반 판단 추가 | Condition Evaluator | `condition-engine` |
| Celery/K8s 등 분산 실행 필요 | Executor | `distributed-executor` |
| 별도 팀이 독립적으로 개발/배포해야 할 때 | 해당 모듈 | 개별 판단 |

#### 3.1.5 책임 요약

- 워크플로우 정의 파싱 (YAML/JSON → DAG)
- 스텝 간 순차/병렬 실행 제어
- 조건 분기 평가 (threshold, operator 기반)
- `$변수` 참조 해석 및 스텝 간 데이터 전달
- 에러 핸들링 및 fallback 경로 실행
- 실행 로그 및 상태 추적

**워크플로우 정의 포맷 (예시):**

```yaml
# scenario_2_2_cloud_fallback.yaml
workflow:
  name: "구름 기반 분석 실패 → SAR 전환"
  version: "1.0"

  inputs:
    optical_image:
      type: GeoTIFF
      source: user
    sar_image:
      type: GeoTIFF
      source: user
      optional: true
    query:
      type: string
      source: user

  steps:
    - id: cloud_seg
      skill: cloud-segmentation
      inputs:
        image: $inputs.optical_image
      params:
        threshold: 0.5

    - id: branch
      type: condition
      expression: "$cloud_seg.output.cloud_ratio < $params.cloud_threshold"
      params:
        cloud_threshold: 0.30
      on_true:
        - id: ship_detect_optical
          skill: ship-detection-optical
          inputs:
            image: $inputs.optical_image
          params:
            confidence_threshold: 0.5
            nms_iou: 0.45
      on_false:
        - id: ship_detect_sar
          skill: ship-detection-sar
          inputs:
            image: $inputs.sar_image
          params:
            confidence_threshold: 0.5
            nms_iou: 0.45

    - id: report
      skill: report-generator
      inputs:
        results: "$branch.output"
        cloud_info: "$cloud_seg.output"

  outputs:
    detection_result: "$branch.output"
    cloud_result: "$cloud_seg.output"
    report: "$report.output"

  error_handling:
    - condition: "$inputs.sar_image == null && $cloud_seg.output.cloud_ratio >= 0.30"
      action: notify
      message: "SAR 영상이 없어 분석 불가. 영상 촬영을 요청하세요."
    - condition: "$cloud_seg.status == failed"
      action: fallback
      fallback_param: cloud_ratio
      source: metadata.cloud_cover
```

**핵심 인터페이스:**

```python
class WorkflowEngine:
    def load(workflow_path: str) -> Workflow
    def execute(workflow: Workflow, inputs: dict) -> WorkflowResult
    def get_status(execution_id: str) -> ExecutionStatus

class Workflow:
    name: str
    steps: List[Step]
    inputs: Dict[str, InputSpec]
    outputs: Dict[str, OutputSpec]
    error_handling: List[ErrorRule]

class Step:
    id: str
    skill: str              # algorithm-registry에 등록된 skill name
    type: str               # "skill" | "condition" | "parallel" | "loop"
    inputs: Dict[str, str]  # $변수 참조
    params: Dict[str, Any]
    on_true: List[Step]     # condition type일 때
    on_false: List[Step]    # condition type일 때

class WorkflowResult:
    execution_id: str
    status: str             # "success" | "partial" | "failed"
    outputs: Dict[str, Any]
    logs: List[LogEntry]
    errors: List[ErrorInfo]
```

---

### 3.2 `algorithm-registry` Plugin

알고리즘 Skill들을 등록하고 검색·호출하는 중앙 레지스트리.

**책임:**
- 알고리즘 Skill 등록/해제
- 카테고리별 검색 (탐지, 분할, 지수계산 등)
- 입력 데이터 타입 기반 호환 알고리즘 검색
- Zero-shot fallback 알고리즘 매핑
- 알고리즘 메타데이터 관리 (I/O 스펙, 파라미터 기본값)

**레지스트리 항목 스키마:**

```yaml
algorithms:
  - id: ship-detection-optical
    name: "선박 탐지 (광학)"
    category: detection
    model: YOLO26-OBB
    sensor_type: optical
    input:
      type: GeoTIFF/PNG
      bands: [R, G, B]
    output:
      type: GeoJSON
      geometry: OBB_polygon
      attributes: [confidence, class]
    params:
      confidence_threshold:
        type: float
        default: 0.5
        range: [0.0, 1.0]
      nms_iou:
        type: float
        default: 0.45
        range: [0.0, 1.0]
    tags: [ship, vessel, marine, optical]
    fallback: ship-detection-sar
```

---

### 3.3 `data-io` Plugin

공간 데이터 입출력 및 변환을 담당하는 플러그인.

**책임:**
- GeoTIFF, GeoJSON, SHP, GeoPackage 읽기/쓰기
- CRS 변환 (EPSG 코드 기반)
- 래스터 타일링/클리핑
- 벡터-래스터 변환
- 메타데이터 추출 (cloud cover, acquisition date 등)

---

## 4. Skill 설계

### 4.1 질의 해석 Skill

#### `query-parser`
사용자 자연어 질의를 파싱하여 워크플로우를 선택하거나 동적으로 구성한다.

| 항목 | 설명 |
|-----|------|
| **트리거** | 모든 사용자 자연어 입력 |
| **입력** | `query: string`, `available_images: list`, `algorithm_registry: ref` |
| **출력** | `workflow_id: string` 또는 `dynamic_workflow: Workflow` |
| **핵심 로직** | 1. 의도 분류 (탐지/분할/분석/모니터링) |
|              | 2. 대상 객체 추출 (선박, 건물, 도로, 태양광 등) |
|              | 3. 조건 파싱 ("구름이 30% 미만이면...") |
|              | 4. 사전정의 워크플로우 매칭 or 동적 구성 |
|              | 5. Zero-shot 필요 여부 판단 |

**질의 → 시나리오 매핑 규칙:**

```
"표류 선박 찾아줘"                    → scenario_2_1 (표류 선박 탐지)
"선박 탐지해줘" + 구름 많은 영상       → scenario_2_2 (구름 → SAR 전환)
"해양 환경 분석해줘"                  → scenario_2_3 (해양 복합 분석)
"구름이 X% 미만이면 Y 해줘"          → scenario_2_4 (조건 분기)
"건물과 도로 추출해줘"               → scenario_2_5 (다중 분석)
"태양광 패널 찾아줘" (미등록 대상)     → scenario_2_6 (Zero-shot)
"벼 재배 필지 모니터링"              → scenario_2_7 (시계열 모니터링)
"QGIS로 X 처리해줘"                → scenario_2_8 (PyQGIS)
```

---

### 4.2 탐지(Detection) Skills

#### `ship-detection-optical`
| 항목 | 설명 |
|-----|------|
| **모델** | YOLO26-OBB |
| **입력** | GeoTIFF/PNG (광학 위성영상) |
| **출력** | GeoJSON (OBB polygon, confidence, class) |
| **파라미터** | `confidence_threshold: 0.5`, `nms_iou: 0.45` |
| **사용 시나리오** | 2.1, 2.2, 2.3 |

#### `ship-detection-sar`
| 항목 | 설명 |
|-----|------|
| **모델** | YOLO26-OBB |
| **입력** | GeoTIFF/PNG (SAR 위성영상) |
| **출력** | GeoJSON (bbox, confidence, class) |
| **파라미터** | `confidence_threshold: 0.5`, `nms_iou: 0.45` |
| **사용 시나리오** | 2.2, 2.3 |

#### `aquafarm-detection-optical`
| 항목 | 설명 |
|-----|------|
| **모델** | YOLO26-OBB |
| **입력** | GeoTIFF (광학 위성영상) |
| **출력** | GeoJSON (bbox, confidence) |
| **파라미터** | `confidence_threshold: 0.5` |
| **사용 시나리오** | 2.3 |

#### `aquafarm-detection-sar`
| 항목 | 설명 |
|-----|------|
| **모델** | YOLO26-OBB |
| **입력** | GeoTIFF (SAR 위성영상) |
| **출력** | GeoJSON (bbox, confidence) |
| **파라미터** | `confidence_threshold: 0.5` |
| **사용 시나리오** | 2.3 |

#### `zeroshot-detection`
| 항목 | 설명 |
|-----|------|
| **모델** | SAM3 |
| **입력** | GeoTIFF/PNG + `text_prompt: string` |
| **출력** | GeoTIFF/GeoJSON (bbox/polygon, confidence) |
| **파라미터** | `box_threshold: 0.3`, `text_threshold: 0.25` |
| **사용 시나리오** | 2.6 |
| **특이사항** | algorithm-registry에 적합 모델이 없을 때 자동 선택 |

---

### 4.3 분할(Segmentation) Skills

#### `cloud-segmentation`
| 항목 | 설명 |
|-----|------|
| **모델** | U-Net |
| **입력** | GeoTIFF/PNG (광학 영상) |
| **출력** | GeoTIFF (Binary mask) + `cloud_ratio: float` |
| **파라미터** | `threshold: 0.5` |
| **사용 시나리오** | 2.2, 2.4 |
| **Fallback** | 실패 시 metadata `cloud_cover` 값 사용 |

#### `land-cover-segmentation`
| 항목 | 설명 |
|-----|------|
| **모델** | SegFormer |
| **입력** | GeoTIFF/PNG |
| **출력** | GeoTIFF (Class mask) + GeoJSON (polygons) |
| **사용 시나리오** | 2.4 |

#### `building-segmentation`
| 항목 | 설명 |
|-----|------|
| **모델** | U-Net |
| **입력** | GeoTIFF/PNG |
| **출력** | GeoTIFF (Binary mask) + GeoJSON (polygons) |
| **파라미터** | `threshold: 0.5` |
| **사용 시나리오** | 2.5 |

#### `road-segmentation`
| 항목 | 설명 |
|-----|------|
| **모델** | U-Net |
| **입력** | GeoTIFF/PNG |
| **출력** | GeoTIFF (Binary mask) + GeoJSON (polylines) |
| **파라미터** | `threshold: 0.5` |
| **사용 시나리오** | 2.5 |

#### `water-segmentation`
| 항목 | 설명 |
|-----|------|
| **모델** | NDWI 지수계산 / U-Net |
| **입력** | GeoTIFF (Multispectral: Green, NIR) |
| **출력** | GeoTIFF (Binary water mask) |
| **파라미터** | `ndwi_threshold: 0.0` |
| **사용 시나리오** | 2.7 |

---

### 4.4 지수계산/통계 Skills

#### `ndvi-calculator`
| 항목 | 설명 |
|-----|------|
| **방법** | (NIR - Red) / (NIR + Red) |
| **입력** | GeoTIFF (Multispectral: Red, NIR) |
| **출력** | GeoTIFF (Float32, -1 ~ 1) |
| **사용 시나리오** | 2.7 |

#### `ndwi-calculator`
| 항목 | 설명 |
|-----|------|
| **방법** | (Green - NIR) / (Green + NIR) |
| **입력** | GeoTIFF (Multispectral: Green, NIR) |
| **출력** | GeoTIFF (Float32) |
| **사용 시나리오** | 2.7 |

#### `zonal-statistics`
| 항목 | 설명 |
|-----|------|
| **방법** | Zonal Statistics (GDAL/rasterstats) |
| **입력** | Raster (data) + Vector (zones) |
| **출력** | Vector (zones + stats attributes) |
| **파라미터** | `stats: [mean, std, min, max]` |
| **사용 시나리오** | 2.7 |

---

### 4.5 GIS 처리 Skills

#### `spatial-intersect`
| 항목 | 설명 |
|-----|------|
| **방법** | GDAL/OGR Intersection |
| **입력** | Raster (mask) + Vector (polygons) |
| **출력** | Vector (filtered polygons) |
| **파라미터** | `operation: intersect` |
| **사용 시나리오** | 2.7 |

#### `raster-mask`
| 항목 | 설명 |
|-----|------|
| **방법** | GDAL Raster Masking |
| **입력** | Raster (data) + Vector/Raster (mask) |
| **출력** | Raster (masked data) |
| **파라미터** | `nodata_value: -9999` |
| **사용 시나리오** | 2.7 |

#### `pyqgis-agent`
| 항목 | 설명 |
|-----|------|
| **방법** | PyQGIS Processing (TBD) |
| **입력** | Raster/Vector + 자연어 요청 |
| **출력** | GeoTIFF / GeoJSON / GeoPackage |
| **사용 시나리오** | 2.8 |
| **상태** | TBD - 2차 구현 |

---

### 4.6 유틸리티 Skills

#### `geojson-merge`
| 항목 | 설명 |
|-----|------|
| **입력** | 다수의 GeoJSON 파일 |
| **출력** | 통합 GeoJSON (레이어 구분) |
| **파라미터** | `merge_strategy: layer_separate \| union` |
| **사용 시나리오** | 2.5 |

#### `data-matcher`
| 항목 | 설명 |
|-----|------|
| **입력** | 탐지 결과 GeoJSON + 참조 CSV/JSON (정적데이터) |
| **출력** | 매칭 결과 JSON (matched/unmatched) |
| **파라미터** | `matching_tolerance: 10m` |
| **사용 시나리오** | 2.1 |

#### `report-generator`
| 항목 | 설명 |
|-----|------|
| **입력** | 분석 결과 (다수), 메타데이터 |
| **출력** | Text / PDF / JSON 보고서 |
| **사용 시나리오** | 전체 |

---

## 5. 워크플로우 시나리오별 구현 매핑

### 5.1 시나리오 2.1: 표류 선박 탐지

```
[query-parser] → scenario_2_1 선택
    │
    ▼
[workflow-engine] 실행:
    │
    ├─ Step 1: 입력 검증 (영상, 신고위치, 정적데이터)
    ├─ Step 2: 타일 선정 (search_radius: 1km 기반)
    ├─ Step 3: [ship-detection-optical] 실행
    ├─ Step 4: [data-matcher] 탐지결과 ↔ 정적데이터 비교
    ├─ Step 5: 표류 선박 식별
    └─ Step 6: [report-generator] 결과 보고서 생성
```

### 5.2 시나리오 2.2: 구름 → SAR 전환

```
[query-parser] → scenario_2_2 선택
    │
    ▼
[workflow-engine] 실행:
    │
    ├─ Step 1: [cloud-segmentation] 구름 비율 측정
    ├─ Step 2: 조건 분기 (cloud_ratio < 30%)
    │   ├─ TRUE  → [ship-detection-optical]
    │   └─ FALSE → [ship-detection-sar]
    └─ Step 3: [report-generator]
```

### 5.3 시나리오 2.3: 해양 환경 복합 분석

```
[query-parser] → "해양 환경" 질의 분해
    │
    ▼
[workflow-engine] 병렬 실행:
    │
    ├─ 병렬 그룹 A (선박):
    │   ├─ [ship-detection-optical]
    │   └─ [ship-detection-sar]
    │
    ├─ 병렬 그룹 B (양식장):
    │   ├─ [aquafarm-detection-optical]
    │   └─ [aquafarm-detection-sar]
    │
    └─ [report-generator] 통합 보고서
```

### 5.4 시나리오 2.4: 구름 비율 조건 분기

```
[query-parser] → 조건 파싱 ("구름 < 30%이면 토지피복 분할")
    │
    ▼
[workflow-engine] 실행:
    │
    ├─ Step 1: [cloud-segmentation]
    ├─ Step 2: 조건 평가 (cloud_ratio < user_threshold)
    │   ├─ TRUE  → [land-cover-segmentation]
    │   └─ FALSE → 조건 불충족 알림 반환
    └─ Step 3: [report-generator]
```

### 5.5 시나리오 2.5: 다중 분석 (건물 + 도로)

```
[query-parser] → 다중 대상 인식 (건물, 도로)
    │
    ▼
[workflow-engine] 실행:
    │
    ├─ 병렬 실행:
    │   ├─ [building-segmentation]
    │   └─ [road-segmentation]
    │
    ├─ [geojson-merge] 결과 통합
    └─ [report-generator]
```

### 5.6 시나리오 2.6: Zero-shot 탐지

```
[query-parser] → 대상 추출 ("태양광 패널")
    │
    ▼
[algorithm-registry] → "태양광 패널" 검색 → 매칭 없음
    │
    ▼
[workflow-engine] 실행:
    │
    ├─ Step 1: [zeroshot-detection] (text_prompt: "solar panel")
    └─ Step 2: [report-generator]
```

### 5.7 시나리오 2.7: 벼 재배 시계열 모니터링

```
[query-parser] → scenario_2_7 선택
    │
    ▼
[workflow-engine] 다단계 파이프라인:
    │
    ├─ Phase 1: 벼 재배 필지 확정
    │   ├─ [water-segmentation] → 담수 마스크
    │   └─ [spatial-intersect] → 담수마스크 × 팜맵("논") → ROI
    │
    ├─ Phase 2: 시계열 NDVI 산출 (loop: 각 날짜별)
    │   ├─ [ndvi-calculator] → NDVI 래스터
    │   └─ [raster-mask] → ROI 마스킹
    │
    └─ Phase 3: 결과 생성
        ├─ [zonal-statistics] → 필지별 NDVI 통계
        └─ [report-generator] → 시계열 그래프 + 보고서
```

### 5.8 시나리오 2.8: PyQGIS 에이전트 (TBD)

```
[query-parser] → PyQGIS 처리 요청 인식
    │
    ▼
[pyqgis-agent] → 동적 QGIS 도구 선택 및 실행
```

---

## 6. 에러 핸들링 전략

### 6.1 공통 에러 핸들링 패턴

| 패턴 | 설명 | 적용 시나리오 |
|------|------|-------------|
| **fallback-sensor** | 광학 실패 → SAR 전환 | 2.2 |
| **fallback-method** | 알고리즘 실패 → 대체 방법 | 2.4 (seg → metadata), 2.7 (NDWI → threshold) |
| **fallback-model** | 사전정의 없음 → Zero-shot | 2.6 |
| **partial-result** | 일부 실패 → 성공분만 반환 | 2.3, 2.5 |
| **radius-expand** | 미탐지 → 탐색 범위 확대 | 2.1 |
| **manual-fallback** | 자동 처리 불가 → 수동 확인 요청 | 전체 |

### 6.2 에러 핸들링 구현 방식

```yaml
error_handling:
  strategy: fallback | retry | notify | partial
  max_retries: 2
  fallback_chain:
    - skill: alternative-skill
      params: {...}
    - action: notify_user
      message: "분석 불가..."
```

---

## 7. 디렉토리 구조

```
satassiloop/
├── prd.md                              # 본 문서
├── 워크플로우_시나리오_정의서_v1.docx       # 원본 정의서
│
├── plugins/
│   ├── workflow-engine/                # 단일 플러그인, 내부 모듈 분리
│   │   ├── __init__.py
│   │   ├── engine.py                   # Facade 진입점 (load, execute, get_status)
│   │   ├── parser.py                   # YAML → DAG 변환
│   │   ├── variable.py                 # $변수 참조 해석 및 데이터 바인딩
│   │   ├── executor.py                 # 순차/병렬/루프 실행 제어 (asyncio)
│   │   ├── condition.py                # 조건 분기 평가 (<, >=, ==, &&, ||)
│   │   ├── error_handler.py            # fallback/retry/partial/notify
│   │   └── models.py                   # Workflow, Step, WorkflowResult 타입
│   │
│   ├── algorithm-registry/
│   │   ├── __init__.py
│   │   ├── registry.py                 # 알고리즘 등록/검색
│   │   ├── schemas.py                  # 알고리즘 메타데이터 스키마
│   │   └── algorithms.yaml             # 알고리즘 카탈로그
│   │
│   └── data-io/
│       ├── __init__.py
│       ├── raster.py                   # GeoTIFF 읽기/쓰기
│       ├── vector.py                   # GeoJSON/SHP 읽기/쓰기
│       └── transform.py               # CRS 변환, 타일링
│
├── skills/
│   ├── query-parser/
│   │   ├── skill.yaml                  # Skill 메타데이터
│   │   └── parser.py                   # 자연어 질의 해석
│   │
│   ├── detection/
│   │   ├── ship-detection-optical/
│   │   │   ├── skill.yaml
│   │   │   └── detect.py
│   │   ├── ship-detection-sar/
│   │   │   ├── skill.yaml
│   │   │   └── detect.py
│   │   ├── aquafarm-detection-optical/
│   │   │   ├── skill.yaml
│   │   │   └── detect.py
│   │   ├── aquafarm-detection-sar/
│   │   │   ├── skill.yaml
│   │   │   └── detect.py
│   │   └── zeroshot-detection/
│   │       ├── skill.yaml
│   │       └── detect.py
│   │
│   ├── segmentation/
│   │   ├── cloud-segmentation/
│   │   │   ├── skill.yaml
│   │   │   └── segment.py
│   │   ├── land-cover-segmentation/
│   │   │   ├── skill.yaml
│   │   │   └── segment.py
│   │   ├── building-segmentation/
│   │   │   ├── skill.yaml
│   │   │   └── segment.py
│   │   ├── road-segmentation/
│   │   │   ├── skill.yaml
│   │   │   └── segment.py
│   │   └── water-segmentation/
│   │       ├── skill.yaml
│   │       └── segment.py
│   │
│   ├── index-stats/
│   │   ├── ndvi-calculator/
│   │   │   ├── skill.yaml
│   │   │   └── calculate.py
│   │   ├── ndwi-calculator/
│   │   │   ├── skill.yaml
│   │   │   └── calculate.py
│   │   └── zonal-statistics/
│   │       ├── skill.yaml
│   │       └── calculate.py
│   │
│   ├── spatial/
│   │   ├── spatial-intersect/
│   │   │   ├── skill.yaml
│   │   │   └── process.py
│   │   ├── raster-mask/
│   │   │   ├── skill.yaml
│   │   │   └── process.py
│   │   └── pyqgis-agent/
│   │       ├── skill.yaml
│   │       └── agent.py
│   │
│   └── utility/
│       ├── geojson-merge/
│       │   ├── skill.yaml
│       │   └── merge.py
│       ├── data-matcher/
│       │   ├── skill.yaml
│       │   └── match.py
│       └── report-generator/
│           ├── skill.yaml
│           └── generate.py
│
├── workflows/                          # 사전정의 워크플로우 YAML
│   ├── scenario_2_1_drifting_ship.yaml
│   ├── scenario_2_2_cloud_fallback.yaml
│   ├── scenario_2_3_marine_composite.yaml
│   ├── scenario_2_4_cloud_condition.yaml
│   ├── scenario_2_5_multi_analysis.yaml
│   ├── scenario_2_6_zeroshot.yaml
│   ├── scenario_2_7_rice_monitoring.yaml
│   └── scenario_2_8_pyqgis.yaml
│
├── tests/
│   ├── test_workflow_engine.py
│   ├── test_algorithm_registry.py
│   ├── test_query_parser.py
│   └── test_scenarios/
│       ├── test_scenario_2_1.py
│       ├── test_scenario_2_2.py
│       └── ...
│
└── config/
    ├── default_params.yaml             # 전역 기본 파라미터
    └── algorithm_catalog.yaml          # 알고리즘 카탈로그
```

---

## 8. 구현 로드맵

### Phase 1: 핵심 인프라 (P0)
1. **workflow-engine plugin** - DAG 실행 엔진 (순차, 병렬, 조건분기)
2. **algorithm-registry plugin** - 알고리즘 등록/검색
3. **data-io plugin** - GeoTIFF/GeoJSON 입출력
4. **query-parser skill** - 자연어 질의 해석 기본 구현
5. **cloud-segmentation skill** - 구름 탐지 (조건분기 핵심)
6. **ship-detection-optical/sar skills** - 선박 탐지
7. **report-generator skill** - 결과 보고서 생성
8. 시나리오 2.1, 2.2, 2.3, 2.4 워크플로우 YAML 작성 및 검증

### Phase 2: 확장 분석 (P1)
9. **building/road-segmentation skills**
10. **geojson-merge skill**
11. **zeroshot-detection skill** (SAM3 연동)
12. **water-segmentation, ndvi/ndwi-calculator, zonal-statistics skills**
13. **spatial-intersect, raster-mask skills**
14. 시나리오 2.5, 2.6, 2.7 워크플로우 YAML 작성 및 검증

### Phase 3: 고급 기능 (P2)
15. **pyqgis-agent skill** (동적 GIS 처리)
16. query-parser 고도화 (복합 조건, 시계열 질의 등)
17. 워크플로우 동적 생성 (사전정의 외 ad-hoc 워크플로우)
18. 시나리오 2.8 워크플로우 구현

---

## 9. 기술 스택

| 구분 | 기술 |
|------|------|
| 언어 | Python 3.11+ |
| 워크플로우 정의 | YAML |
| 공간 데이터 | GDAL, Rasterio, Fiona, GeoPandas, Shapely |
| 딥러닝 추론 | ONNX Runtime / TorchServe (모델 서빙) |
| 객체탐지 | Ultralytics YOLO v26 |
| Segmentation | U-Net (PyTorch), SegFormer (HuggingFace) |
| Zero-shot | SAM3 (Meta) |
| 지수계산 | NumPy, Rasterio |
| 통계 | rasterstats, NumPy |
| 보고서 | Jinja2 (템플릿), Matplotlib (차트), ReportLab (PDF) |
| GIS 에이전트 | PyQGIS (Phase 3) |
| 테스트 | pytest, pytest-asyncio |

---

## 10. Skill YAML 스키마 (공통)

각 Skill의 `skill.yaml` 파일은 다음 스키마를 따른다:

```yaml
skill:
  id: "ship-detection-optical"
  name: "선박 탐지 (광학)"
  version: "1.0.0"
  category: "detection"
  description: "광학 위성영상에서 YOLO26-OBB 모델로 선박을 탐지합니다."

  model:
    name: "YOLO26-OBB"
    path: "models/ship_detection_optical.onnx"
    framework: "onnx"

  input:
    - name: "image"
      type: "GeoTIFF"
      required: true
      description: "입력 광학 위성 영상"

  output:
    - name: "detections"
      type: "GeoJSON"
      geometry: "OBB_polygon"
      attributes:
        - confidence: float
        - class: string

  params:
    confidence_threshold:
      type: float
      default: 0.5
      range: [0.0, 1.0]
      description: "탐지 신뢰도 임계값"
    nms_iou:
      type: float
      default: 0.45
      range: [0.0, 1.0]
      description: "NMS IoU 임계값"

  error_handling:
    fallback: "ship-detection-sar"
    retry: 1

  tags: ["ship", "vessel", "marine", "optical", "detection"]
```

---

## 11. 핵심 제약사항 및 고려사항

1. **모델 서빙**: 알고리즘 Skill은 모델 추론 API를 호출하는 래퍼로 구현. 실제 모델은 별도 서빙 인프라(TorchServe/Triton)에서 운영.
2. **데이터 크기**: 위성 영상은 수 GB 규모일 수 있으므로, 타일링 기반 처리 및 스트리밍 I/O 필요.
3. **CRS 일관성**: 모든 공간 데이터는 처리 전 CRS 통일 (기본: EPSG:4326, 한국 영역: EPSG:5186).
4. **병렬 실행**: 독립 스텝은 asyncio 기반 병렬 실행으로 처리 시간 단축.
5. **멱등성**: 각 Skill은 동일 입력에 대해 동일 출력을 보장해야 함.
6. **로깅**: 모든 워크플로우 실행은 전체 실행 로그(입력, 파라미터, 소요시간, 결과)를 기록.
7. **플러그인 단일 원칙**: workflow-engine은 단일 플러그인으로 유지하되, 내부 모듈(parser, executor, condition, variable, error_handler)은 명확히 분리하여 향후 독립 플러그인 승격이 가능하도록 설계한다. 분리 시점은 섹션 3.1.4의 기준을 따른다.
