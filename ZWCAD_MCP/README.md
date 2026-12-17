# HJ 토목영업팀 ZWCAD 2026 MCP 2.2.0

Python 3.14 x64와 pywin32 312, jsonschema 4.26.0 환경에서 검증했습니다.
이미 등록한 PC에서는 재설치하지 않아도 됩니다. 같은 로그인 세션의 ZWCAD에서 탭을 열고 새 Codex 대화에서 zwcad_summary를 요청하세요.

## 설치와 복구

이 폴더에서 python -I -B install.py --install 을 실행합니다.
대화형 설치는 install.py를 더블 클릭합니다. 점검기는 ZWCAD_MCP_Check.py입니다.
현재 등록은 codex mcp get zwcad 로 확인합니다.
같은 배포본에서 python -I -B install.py --remove 로 관리 중인 zwcad만 해제합니다.
기존 config.toml은 변경 직전에 사용자 Codex 설정 폴더에 백업됩니다. 백업 전체를 외부로 보내지 마세요.
설치기는 인터넷으로 종속 패키지를 내려받지 않습니다.

## 코드 구성

- ZWCAD_MCP_2026.py는 stdio 프로토콜, COM 연결, 대상 확인과 편집 승인, 저장을 담당합니다.
- hj_edit.py는 편집 도구와 도면 이벤트 감시, hj_fast.py는 읽기 전용 COM 일괄 조회 모듈입니다.
- hj_civil_tools.py는 분석, 비교와 내보내기 도구를 등록합니다. hj_quantity.py는 원단위 집계와 좌표, 측점, 비교를 처리합니다.
- hj_reports.py는 파일 출력을 담당합니다. hj_excel.mjs는 Codex 번들 Node와 @oai/artifact-tool을 사용합니다. hj_map.py는 reportlab 5.0.1, PyMuPDF 1.28.2 및 Windows 맑은 고딕을 사용합니다.
- codex_client.py는 모델 호출 없이 별도 Codex App Server에서 등록된 MCP를 시험합니다.
- 도구스키마.json에서 입력 조건을 확인하세요. 경로를 직접 받는 쓰기 도구, 원본 저장, 임의 CAD 명령 실행 기능은 없습니다.

## 시험을 반복하는 경우

- python -I -B test_simulated.py 는 모의 객체와 임시 설정만 사용합니다.
- python -I -B test_draw.py --run-test "현재 활성 도면명.dwg" 는 실제 새 도면을 만들고 편집 및 별도 저장합니다. 시작 탭 이름은 확장자를 포함합니다.
- python -I -B test_stage3.py --run-test 는 위 시험으로 만든 HJ_ZWCAD_MCP_TEST.dwg를 선택한 상태에서만 사용합니다. 핸들이 시험 기준과 달라지면 중단합니다. 새 복사본과 보고서를 생성합니다.
- 실제 시험은 현재 작업 폴더에 호출 기록을 남깁니다. 실패 후 중간 결과와 대상 탭을 점검하세요. 기록에는 도면 정보가 포함될 수 있습니다.
- 사용 중에는 원본과 복사본을 구분하세요. 측정값은 중복과 공제를 반영하지 않은 도면 원단위입니다.
