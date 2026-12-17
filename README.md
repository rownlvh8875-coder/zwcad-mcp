# ZWCAD 2026 MCP

Windows에서 실행 중인 ZWCAD 2026을 Codex에 연결하는 로컬 MCP 서버입니다. 도면의 레이어와 객체를 조회하고 토목 물량을 집계하며 작업 복사본에서 도면을 수정할 수 있습니다.

**v2.2.0**　[설치용 소스 ZIP](./ZWCAD_MCP_2.2.0_소스.zip) · [설치 및 복구 안내](./ZWCAD_MCP/README.md) · [도구 15개 입력 규격](./검증/도구스키마.json)

![ZWCAD 2026에서 작성한 시험 도면](./ZWCAD_실제화면.png)

## 시작하기

Windows 11 x64의 ZWCAD 2026 전문가용 한국어판 26.30.0.20272와 Python 3.14.6 x64 환경에서 시험했습니다. Codex CLI가 경로에 있어야 하며 기존 사용자 설정 파일이 필요합니다.

1. 소스 ZIP 또는 저장소를 내려받아 압축을 풉니다. 한국어 [사용설명서](./사용설명서.html)와 [검증 결과표](./검증결과.html)는 저장소 전체를 내려받아 브라우저로 열면 그림과 링크가 함께 표시됩니다.
2. ZWCAD에서 도면을 열고 진행 중인 명령과 대화상자를 종료합니다. Codex와 ZWCAD는 같은 Windows 로그인 세션에서 실행합니다.
3. PowerShell에서 **ZWCAD_MCP** 폴더로 이동합니다. 사용 중인 Python에 아래 패키지가 없다면 조직에서 허용한 패키지 공급원을 통해 준비합니다.

| 기능 | 검증한 의존성 |
| --- | --- |
| COM 및 입력 검증 | pywin32 312, jsonschema 4.26.0 |
| PDF와 PNG | reportlab 5.0.1, PyMuPDF 1.28.2, 맑은 고딕 |
| Excel | Codex 데스크톱의 로컬 Node.js 번들과 @oai/artifact-tool |

설치기는 패키지를 자동으로 내려받지 않습니다. 다음 명령은 설정을 백업하고 zwcad 항목을 등록한 뒤 연결을 확인합니다.

~~~powershell
python -I -B install.py --install
codex mcp get zwcad
python -I -B ZWCAD_MCP_Check.py --json
~~~

Codex의 새 대화에서 아래 문장을 입력합니다.

> zwcad_summary로 현재 도면명과 단위, 레이어 수, 모형 공간의 객체 수를 조회해 줘. 도면은 수정하지 마.

같은 버전의 폴더에서 등록을 해제하려면 다음 명령을 사용합니다.

~~~powershell
python -I -B install.py --remove
~~~

## 업무별 도구

| 작업 | MCP 도구 |
| --- | --- |
| 도면 정보, UCS, 레이어 및 객체 조회 | `zwcad_summary`, `zwcad_context`, `zwcad_layers`, `zwcad_entities` |
| 길이, 면적, 구조물, 중복 후보 및 측점 | `zwcad_measure`, `zwcad_survey`, `zwcad_results`, `zwcad_stations` |
| 신규 도면과 복사본 편집 | `zwcad_work`, `zwcad_plan`, `zwcad_apply`, `zwcad_save` |
| 설계 변경 비교 및 보고서 | `zwcad_compare`, `zwcad_export` |
| 분석 메모리 정리 | `zwcad_forget` |

편집은 현재 MCP 세션에서 만든 새 도면 또는 작업 복사본에 한정합니다. 대상 도면을 전환하면 이전 변경 계획은 무효가 됩니다. 쓰기 작업 중 오류가 나면 결과를 확인한 뒤 다시 계획합니다.

## 시험 도면과 출력 예시

[기준 DWG](./HJ_ZWCAD_MCP_TEST.dwg)와 [변경 DWG](./시험결과/Work_20261218_074955_a8d36a5d5213.dwg)는 기능 검증용으로 새로 만든 도면입니다. 공개 사본에서 마지막 저장자 정보를 변경하고 실제 ZWCAD로 다시 열어 검증했습니다.

| 항목 | 확인한 값 |
| --- | ---: |
| 기준 도면 / 변경 도면의 객체 수 | 9 / 15 |
| 1,000 × 500 경계의 면적 / 둘레 | 500,000 / 3,000 |
| 반지름 100인 원의 면적 / 둘레 | 31,415.93 / 628.32 |
| 정방향 비교 시 추가 / 수정 | 6 / 3 |
| 역방향 비교 시 삭제 / 수정 | 6 / 3 |

[토목 물량표](./시험결과/토목물량표.xlsx) · [설계 변경표](./시험결과/설계변경표.xlsx) · [평면도 PDF](./시험결과/평면도.pdf) · [평면도 PNG](./시험결과/평면도.png) · [CSV와 시험 결과](./시험결과/)

![두 시험 DWG의 형상 및 속성 변경](./시험결과/변경강조도.png)

## 검증과 적용 범위

- 모의 시험은 ZWCAD_MCP 폴더에서 `python -I -B test_simulated.py`로 실행합니다. 실제 시험은 [시험 절차](./ZWCAD_MCP/README.md)에 따라 별도로 실행하며 새 DWG와 보고서를 만듭니다.
- 길이와 면적은 도면 원단위의 단순합입니다. 실제 축척, 구조물 분류, 중복, 겹침 및 공제를 검토한 후 사용합니다. 블록 및 외부참조 내부의 물량은 제외합니다.
- 설계 변경은 같은 계보의 도면 핸들과 추출 속성을 비교합니다. PNG와 PDF는 XY 평면 개략도입니다. 일부 객체와 해치는 표시되지 않습니다.
- MCP 응답에 도면명, 문자, 좌표 등이 포함될 수 있습니다. 업무 도면, 실제 작업 로그와 설정 백업을 공개 저장소에 추가하지 마세요.

[모의 시험 결과](./검증/모의시험.txt) · [시험 호출 기록](./검증/실제호출기록.json) · [공개 파일 SHA-256](./검증/SHA256SUMS.txt)
