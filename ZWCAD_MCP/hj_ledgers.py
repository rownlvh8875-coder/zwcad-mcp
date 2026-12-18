"""Separate evidence sheets to avoid double counting the alignment and component quantities."""
import math
LABELS={"model":"모형","block":"블록","xref":"외부참조"}
ISSUES={"OUTSIDE":"공구 밖 잔량","SHARED":"공유선 제외","UNMAPPED":"미배정","CONFLICT":"규칙 충돌","UNMEASURED":"측정 불가","DUPLICATE_CANDIDATE":"중복 후보 포함",
        "NONUNIFORM":"비균일 배율","XREF_UNAVAILABLE":"외부참조 접근 불가","DYNAMIC_OR_ANONYMOUS":"동적 또는 익명 블록",
        "UNSUPPORTED_ENTITY":"미지원 객체","UNIT_FACTOR":"삽입 단위 계수 불일치","XREF_EXCLUDED":"외부참조 제외",
        "CYCLE":"순환참조","DEPTH":"중첩 한도","XREF_EMPTY_OR_UNLOADED":"비었거나 로드되지 않은 참조"}
def add(s,tables):
    def sheet(name,header,rows,note):
        if rows:tables.append(dict(name=name,header=header.split("/"),rows=rows,note=note))
    import hj_stage6
    hj_stage6.sheets(s,sheet)
    import hj_stage5_tables
    hj_stage5_tables.add(s,sheet)
    if "internals" in s:
        sheet("참조 삽입","삽입 경로/원본 블록/최상위 레이어/실효 레이어/참조 유형/깊이/누적 배율/하위 수",
            [[r["path"],r["block"],r["root_layer"],r["layer"],LABELS[r["source"]],r["depth"],r["xy_scale"],r["children"]] for r in s["instances"]],
            "실제 삽입별 전체 정의 기준. 숨김과 잘림은 반영하지 않습니다.")
        sheet("참조 내부","객체 경로/블록/최상위 레이어/실효 레이어/출처/유형/배율/원단위 연장/원단위² 면적",
            [[r["path"],r["block"],r["root_layer"],r["layer"],LABELS[r["source"]],r["kind"],r["xy_scale"],r.get("length"),r.get("area")] for r in s["internals"]],
            "삽입 변환을 반영한 객체별 측정값입니다. 닫힌 경계의 연장은 둘레입니다.")
        sheet("참조 제외","경로/블록/최상위 레이어/사유/코드",
            [[r["path"],r["block"],r["root_layer"],ISSUES.get(r["issue"],r["issue"]),r["issue"]] for r in s["reference_issues"]],
            "해당 객체나 하위 정의는 내부 물량에서 제외했습니다.")
    if "lots" in s:
        def group(r):return (r["lot"],r["item"],r["measure"])
        ids={group(r):i for i,r in enumerate(s["lots"],1)}
        sheet("공구 물량","공구/공종/단위/산출량/객체 수/모형 수/블록 수/외부참조 수/그룹 번호",
            [[r["lot"],r["item"],r["unit"],r["total"],r["count"],*[r["sources"].get(k,0) for k in LABELS],ids[group(r)]] for r in s["lots"]],
            "경계 분할 결과입니다. 한 객체가 여러 공구에 걸치면 공구마다 한 번씩 셉니다." if "zones" in s else "규칙에 유일하게 배정된 객체만 집계합니다. 노선 연장표와 별도로 검토하세요.")
        sheet("물량 근거","공구/공종/단위/측정값/환산 전/출처/최상위 레이어/실효 레이어/경로/규칙 번호/그룹 번호",
            [[r["lot"],r["item"],r["unit"],r["value"],r["raw"],LABELS[r["source"]],r["root_layer"],r["layer"],r["path"],r["rule"],ids[group(r)]] for r in s["lot_items"]],
            "경로는 최상위 핸들부터 내부 객체까지 삽입 순서를 따릅니다.")
        sheet("배정 확인","객체 경로/레이어/확인 사항/관련 규칙 또는 경로",
            [[r["path"],r["layer"],ISSUES.get(r["issue"],r["issue"]),r["other"]] for r in s["lot_issues"]],
            "미배정·충돌·측정 불가는 합계에서 제외합니다. 중복 후보는 현황 검토 전까지 합계에 포함합니다.")
        sheet("배정 규칙","번호/공구/공종/수량 기준/출처/최상위 레이어/실효 레이어/레이어 접두어/블록/유형/최상위 핸들/상태",
            [[i,*[r.get(k) for k in ("lot","item","measure","source","root_layer","layer","layer_prefix","block","kind","root_handle")],
             "배정 없음" if i in s["lot_summary"]["unused_rules"] else "사용"] for i,r in enumerate(s["lot_rules"],1)],
            "한 행의 모든 조건을 적용합니다. 빈칸은 해당 조건을 제한하지 않습니다.")
    if "rail" in s:
        sheet("공구 연장","공구/총연장 m/직선 m/곡선 m/전체 대비",
            [[r["lot"] or "미배정",r["length_m"],r["straight_m"],r["curve_m"],r["length_m"]/s["rail"]["length_m"]] for r in s["rail_lots"]],
            "확인된 공구 측점으로 중심선을 분할했습니다. 분모는 분석한 중심선 전 구간입니다.")
        sheet("구조물 연장","공구/구분/연장 m/공구 대비/그룹 번호",
            [[r["lot"] or "미배정",p["name"] or "미분류",p["length_m"],p["length_m"]/r["length_m"],idx] for idx,(r,p) in enumerate(((r,p) for r in s["rail_lots"] for p in r["structures"]),1)],
            "사용자가 지정한 구간만 분류합니다. 분모는 해당 공구의 중심선 연장입니다.")
        sheet("철도 선형","구간/객체 경로/방향/선형/시점 m/종점 m/연장 m/반경 m/중심각 °/시작 접선각 °/끝 접선각 °/접속 오차 m/접선 차이 °",
            [[v["index"],v["path"],"역방향" if v["reverse"] else "정방향",v["turn"],v["from_m"],v["to_m"],v["length_m"],v["radius_m"],
              math.degrees(v["angle_rad"]),v["start_deg"],v["end_deg"],v["gap_m"],v["heading_change_deg"]] for v in s["rail_segments"]],
            "평면 중심선 기준입니다. 양의 중심각은 좌회전이고 직선의 반경은 빈칸입니다.")
        sheet("구간 분할","공구/구분/선형/시점 m/종점 m/연장 m/반경 m/원구간",
            [[r["lot"] or "미배정",r["structure"] or "미분류",r["turn"],r["from_m"],r["to_m"],r["length_m"],r["radius_m"],r["segment"]] for r in s["rail_spans"]],
            "선형 변화점과 공구·구조물 경계에서 원래 중심선을 분할했습니다.")
        sheet("철도 측점","측점 m/공구/구분/원구간/중심 X/중심 Y/고도 Z/접선각 °",
            [[r["station_m"],r["lot"] or "미배정",r["structure"] or "미분류",r["segment"],r["x"],r["y"],r["z"],r["heading_deg"]] for r in s["rail_stations"]],
            "좌표는 WCS 도면 원단위, 측점은 m입니다. 공구 경계는 다음 구간에 배정하고 종점을 포함했습니다.")
