# ZWCAD 2026 MCP 8.0.0

Windows 11 x64, ZWCAD 2026 한국어판, 같은 Windows 로그인 세션의 Codex에서 사용하는 로컬 stdio 서버입니다. [8단계 실무 안내](8단계_실무안내.md)는 공고·내역 대조, 심사조건, 공동수급 대안, 차입·원자재·공기 위험, 위원회 안건 작성을 다룹니다. [7단계 실무 안내](7단계_실무안내.md)에서 월별 자금계획, 목표수익률에 따른 투찰액과 로컬 회사 양식 등록 방법을 확인하세요. [6단계 실무 안내](6단계_실무안내.md)는 도면 설계표 판독, 철도 설계기준 예비 검토, 공동수급 손익과 Excel 저장 연동을 설명합니다. [5단계 실무 안내](5단계_실무안내.md)는 경계 분할, 종단·완화곡선·캔트, 실행원가와 손익 검토를 설명합니다. [4단계 실무 안내](4단계_실무안내.md)에서 참조 내부 산출부터 공구별 집계, 철도 노선 분석, 수주심의 보고서 작성까지 따라 할 수 있습니다. [도구 입력 규격](도구스키마.json)과 [3단계 기본 기능 안내](3단계_실무안내.md)도 함께 제공합니다.

## 설치와 복구

1. 실행 환경은 Python 3.14.6 x64, pywin32 312, jsonschema 4.26.0입니다. 순면적 및 다각형 해치는 Shapely 2.1.2와 NumPy 2.5.0, PDF·PNG는 reportlab 5.0.1과 PyMuPDF 1.28.2, Windows 맑은 고딕을 사용합니다. Excel은 이 PC의 Codex 로컬 Node 번들과 @oai/artifact-tool이 필요합니다. 패키지가 누락된 경우 조직에서 허용한 공급원을 통해 준비합니다. 설치 프로그램은 인터넷으로 패키지를 내려받지 않습니다.
2. 기존 사용자 Codex 설정 파일과 명령줄에서 실행되는 codex가 필요합니다. ZWCAD에서 검사용 도면을 열고 명령과 대화상자를 종료합니다.
3. 이 폴더에서 아래 명령을 실행합니다. 설치 전용 스크립트를 더블 클릭하면 대화형 설치를 진행합니다.

~~~powershell
python -I -B install.py --install
codex mcp get zwcad
python -I -B ZWCAD_MCP_Check.py --json
~~~

4. 새 Codex 대화에서 “ZWCAD 현재 도면을 수정하지 말고 도면명과 모형 공간 객체 수만 확인해줘”라고 요청합니다. 목록에 새 도구가 보이지 않을 때는 Codex를 완전히 종료하고 다시 실행합니다.
5. 등록을 해제하려면 동일한 설치본의 폴더에서 `python -I -B install.py --remove`를 실행하고 해제 대화상자를 확인합니다. 이전판으로 돌아갈 때는 먼저 현재 판을 해제하고 보관한 이전판의 install.py --install을 실행하세요. 설정 전체를 덮어쓰지 마세요. 설정은 변경 직전 Codex 설정 폴더의 config.toml.zwcad-일시.bak에 백업되며 도면과 설치 폴더는 유지됩니다. 직접 수정한 등록은 자동 교체하지 않습니다.

## 도구 38개

| 목적 | 이름에서 zwcad_를 생략한 목록 |
| --- | --- |
| 활성 도면, 단위, 참조, 레이어와 객체 | summary, context, layers, entities, inventory |
| 물량과 측점 | measure, survey, results, stations, net_area, chainage |
| 공구별 집계, 수평 선형 분석, 수주심의 물량 검토 | lots, rail, review |
| 공구 경계 분할, 종단·캔트, 공사비·손익 | split, profile, budget |
| 설계표, 기준 검토, 공동수급 손익, 보고서 연동 | tables, standards, finance, link, sync |
| 입찰공고·안내서, 설계·원가, 낙찰 조건 | tender, costlink, award |
| 월별 차입, 위험·지분, 참여 검토, 심의 초안 | liquidity, allocation, participation, dossier |
| 월별 현금흐름과 투찰 역산 | cashflow, bid |
| 작업 도면과 승인 편집 | work, plan, apply, save |
| 비교, 로컬 파일과 분석 세션 | compare, export, forget |

## 구성과 시험

- ZWCAD_MCP_2026.py가 stdio, 연결, 대상 확인, 작업 승인과 저장을 처리합니다. hj_edit.py는 이벤트 감시와 편집, hj_fast.py는 COM 일괄 조회를 담당합니다.
- hj_civil_tools.py는 도구 등록과 분석 세션, hj_quantity.py는 형상·물량·비교, hj_engineering.py는 경계 연산과 측점표를 처리합니다.
- hj_reports.py와 hj_excel.mjs가 표를 내보냅니다. hj_map.py가 평면도와 변경 강조도, hj_takeoff_map.py가 순면적 검토도를 생성합니다.
- hj_references.py는 삽입별 변환, hj_lots.py는 공구 규칙, hj_rail.py는 노선, hj_ledgers.py는 산출 근거표를 담당합니다. hj_review.py와 hj_review.mjs는 노선도와 보고서를 만듭니다. PowerPoint 생성에도 Excel과 동일한 로컬 Node 번들이 필요합니다.
- hj_stage5.py에서 분석 간 의존 관계를 관리합니다. hj_split.py는 도면의 공구 경계를, hj_profile.py와 hj_profile_plot.py는 종단과 캔트를 처리합니다. hj_budget.py는 원화 기준 손익, hj_stage5_tables.py는 산출 근거표를 담당합니다.
- hj_stage6.py에서 신규 도구와 결과표를 연결합니다. hj_tables.py는 표 원문, hj_standards.py는 지정한 고시 판본, hj_finance.py는 공구별 지분과 원가 증감, hj_link.py는 지정한 로컬 Excel 파일의 저장과 보고서 갱신을 처리합니다.
- hj_stage7.py는 월별 기성 회수, 원가 지급, 자금 부족과 투찰액을 계산합니다. hj_committee.py는 등록한 양식 복사본에 Microsoft PowerPoint를 통해 결과를 입력합니다. register_form.py는 사용자가 로컬에서 실행하는 양식 등록 도구입니다.
- hj_stage8.py는 8단계 도구의 호출 순서와 무효화를 처리합니다. hj_sources.py는 공고와 원가 입력, hj_strategy.py는 입찰·재무 분석, hj_dossier.py와 hj_checkdoc.py는 참여 판단표와 심의 양식을 담당합니다. 로컬 입력용 openpyxl과 olefile, 서식 등록용 lxml, Codex 번들의 python-docx, 회사 양식 출력용 Microsoft Office가 필요합니다.
- codex_client.py는 모델 호출 없이 등록된 서버를 Codex App Server를 통해 시험합니다. 자동화 시험 중에는 도면을 전환하거나 편집하지 마세요.

| 명령 | 시험 범위 |
| --- | --- |
| python -I -B test_simulated.py | 가상 COM 객체와 임시 설정 파일 |
| python -I -B test_engineering.py | 경계 검증, 합집합, 비교, 측점, 도구 스키마 |
| python -I -B test_stage8.py | 원문 충돌·변경, 심사와 계산 경계, 지분, 차입과 입력 보호 등 10개 시험 |
| python -I -B test_live_v8.py --run-test | 새 가상 DWG와 모의 공고·내역으로 종합검토까지 실행합니다. --company-test로 대체하면 등록한 로컬 서식을 사용합니다. |
| python -I -B test_stage7.py | 현금흐름 대사, 미회수, 월별 시차, 투찰 하한, 지분별 반올림, 입력 보호 등 19개 시험 |
| python -I -B test_live_v7.py --run-test | 별도 ZWCAD 새 가상 도면과 현금흐름·투찰 역산 결과, Excel과 상세 보고서를 생성합니다. --company-test로 대체하면 사전에 등록한 회사 양식도 생성합니다. --data-only는 파일 보고서를 생략합니다. |
| python -I -B test_stage6.py | 표 판독과 오류, 설계조건, 지분 배정과 합계, 감시기 입력 및 수정본 보존 19개 시험 |
| python -I -B test_live_v6.py --run-test | 별도 ZWCAD에서 새 DWG에 TABLE과 문자표 작성 후 재개방, 설계 검토와 재무 분석, Excel 및 연동 보고서 작성. 감시기는 꺼진 상태로 생성. --data-only 옵션으로 대체하면 보고서 생성 생략 |
| python -I -B test_stage5.py | 경계·원호·면적·종단·완화곡선·캔트·손익·의존 관계 등 23개 시험 |
| python -I -B test_live_v5.py --run-test | 별도 ZWCAD 프로세스에서 시험용 DWG 2장, 종단·단가 가정표와 손익을 포함한 보고서 생성. 현재 폴더에 HJ_v5_ 결과 폴더 생성 |
| python -I -B test_stage4.py | 참조 좌표·누락, 배정 충돌, 중복, 선형 연결·구간 검증 등 18개 시험 |
| python -I -B test_live_v4.py --run-test | 별도의 숨겨진 ZWCAD 프로세스에서 새 가상 노선과 참조 DWG 작성·재개방, 공구 검산, Excel·CSV·수주심의 자료 생성. 현재 작업 폴더에 HJ_v4_ 결과 폴더 생성 |
| python -I -B test_live_v3.py --run-test "활성 도면명.dwg" | 실제 ZWCAD에서 신규 mm 시험 도면 두 장 작성·저장·비교. 현재 작업 폴더에 별도 HJ_v3_ 결과 폴더 생성 |
| python -I -B test_draw.py --run-test "활성 도면명.dwg" | 2단계 신규 도면 작성과 저장 |
| python -I -B test_stage3.py --run-test | 기존 시험으로 생성한 로컬 HJ_ZWCAD_MCP_TEST.dwg를 활성화한 상태에서만 복사 편집과 보고서 생성. 핸들 기준 일치 필요 |

실도면 시험은 도면과 보고서를 생성하는 명시적 시험입니다. 실패 시 저장 및 수정 상태를 점검한 후 재시도합니다. 도면, 호출 기록, 설치 백업과 생성 파일은 내부 정보로 관리하세요.


## MCP로 전달되는 정보

로컬 서버는 DWG, 공고, 내역서와 양식 파일을 GitHub로 전송하지 않습니다. Codex가 호출한 도구의 반환값은 대화 및 모델 처리 범위에 들어갑니다. 조회 범위에 따라 도면명, 레이어·블록명, 핸들, 좌표·치수와 도면 문자, 표 내용, 공고 발췌문과 위치, 구성사·단가·지분, 차입액, 추정 손익과 보고서 결과 경로가 포함됩니다. 필요 범위로 도면과 결과표를 제한하고 식별 정보가 없는 사본을 우선 사용하세요. 설치 정보, 로그, 심의자료와 연동 폴더는 조직의 내부 자료 관리 기준에 따라 보관합니다.
