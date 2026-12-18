"""Numeric evidence shared by the CSV and formula-backed XLSX exports."""
def add(s,sheet):
    def take(key,fields):return [[r.get(v) for v in fields.split()] for r in s[key]]
    if "zones" in s:
        sheet("공구 경계","공구/폐합 경로",take("zones","lot path"),"WCS XY 투영. 공구 내부의 겹침은 허용하지 않습니다.")
        sheet("분할 검산","경로/공종/단위/분할 전/공구 배정/공구 밖/공유선/잔차/배정 공구 수",take("split_checks","path item unit original assigned outside border error parts"),
              "잔차는 분할 전 수량에서 공구 배정량, 공구 밖 수량, 공유선 수량을 뺀 값입니다.")
    if "profile" in s:
        v=s["profile"]
        sheet("종단 교점","측점 m/교점고 m/종곡선장 m",take("vertical_input","station_m elevation_m curve_m"),v["basis"]+"  /  곡선장 공란은 0입니다.")
        sheet("종단 선형","시점 m/종점 m/수평장 m/시점고 m/종점고 m/시작 기울기 ‰/끝 기울기 ‰/경사장 m/구분",
              take("vertical_segments","from_m to_m length_m start_z end_z grade_in grade_out slope_length_m shape"),"입력 교점의 대칭 포물선과 직선. 경사장은 검토용이며 공사비에 가산하지 않습니다.")
        sheet("완화곡선","시점 m/종점 m/길이 m/시작 반경 m/끝 반경 m/매개변수 A m/회전각 °/원선형 대비 차이 °",
              take("transitions","from_m to_m length_m start_radius_m end_radius_m A_m turn_deg delta_deg"),"반경 0은 직선, 좌곡선은 양수, 우곡선은 음수입니다. 측점별 곡률 분석이며 평면 좌표를 바꾸지 않습니다.")
        sheet("캔트 입력","측점 m/설정 캔트 mm",take("cant_input","station_m cant_mm"),v["basis"]+"  /  측점 사이 선형 보간. 좌곡선 방향 양수.")
        sheet("종단과 캔트","측점 m/위치/계획고 m/기울기 ‰/곡률 1／m/설정 캔트 mm/평형 캔트 mm/부족 mm/초과 mm",
              take("profile_points","station_m side elevation_m grade_permille curvature cant_mm equilibrium_mm deficiency_mm excess_mm"),
              f'속도 {v["speed_kmh"]}km/h, 평형캔트 계수 {v["cant_factor"]}. 직전과 이후는 같은 측점의 좌우 극한입니다.')
        sheet("선형 요약","속도 km／h/캔트 계수/경사장 m/최대 절대 기울기 ‰/최대 캔트 변화율 mm／s/곡률 불연속 수/최대 부족 mm/최대 초과 mm",
              [[v["speed_kmh"],v["cant_factor"],v["slope_length_m"],v["max_grade_permille"],v["max_cant_rate_mm_s"],v["curvature_jumps"],v["max_deficiency"]["value"],v["max_excess"]["value"]]],
              "설계 입력값에 따른 분석이며 기준 적합성은 별도 검토합니다.")
    if "budget" not in s:return
    b=s["budget"]
    caption=("가상 단가" if b["scenario"]=="example" else "입력 단가")+(" · 일부 제외" if b["partial"] else "")+"  /  부가세 제외  /  "+b["basis"]
    sheet("공사비 내역","공구/근거/공종/단위/수량/도급단가 원/실행단가 원/공사비 원/직접비 원/근거 그룹 번호/공구 번호",
          [[v["lot"],"공구 물량" if v["source"]=="quantity" else "구조물 연장",v["item"],v["unit"],v["quantity"],v["price_won"],v["unit_cost_won"],
            v["revenue_won"],v["direct_won"],v["row"]-6,v["group"]] for v in s["budget_lines"]],caption+"  /  수량은 소수점 6자리, 금액은 행마다 원 단위 반올림")
    cols="공사비 원/직접비 원/간접비율/간접비 원/고정비 원/실행원가 원/예상이익 원/예상수익률"
    fields="revenue_won direct_won indirect_rate indirect_won fixed_won cost_won profit_won margin"
    sheet("공구 손익","공구/"+cols+"/공구 번호",take("budget_lots","lot "+fields+" group"),caption+"  /  직접비 × 간접비율 + 고정비를 직접비에 가산")
    sheet("수주 손익","범위/"+cols,[["전체"]+[b.get(k) for k in fields.split()]],caption+"  /  예상수익률은 예상이익을 공사비로 나눈 값입니다.")
    sheet("원가 민감도","실행원가 변동률/공사비 원/변동 원가 원/예상이익 원/예상수익률",
          take("scenarios","change revenue_won cost_won profit_won margin"),caption+"  /  공사비를 고정하고 실행원가 합계에 변동률을 적용합니다.")
