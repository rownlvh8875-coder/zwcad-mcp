// The builder consumes a compact summary and a local CAD plan, never a file path from the request.
import fs from "node:fs/promises";
import {randomUUID} from "node:crypto";
import {Presentation,PresentationFile,FileBlob} from "@oai/artifact-tool";
let input="";
for await(const part of process.stdin)input+=part.toString("ascii");
const d=JSON.parse(input),r=d.rail;
const font="Malgun Gothic";
const ink="#142F48", muted="#415C71", teal="#006B60", white="#FFFFFF";
const fmt=v=>v==null?"해당 없음":Number(v).toLocaleString("ko-KR",{maximumFractionDigits:3});
const pct=v=>(100*v).toFixed(1)+"%";
const sum=(rows,fn)=>rows.reduce((v,z)=>v+fn(z),0);
const box=(left,top,width,height)=>({left,top,width,height});
const style=(size,color=ink,bold=false,align="left")=>({
  typeface:font,fontSize:size+"pt",color,bold,alignment:align,verticalAlignment:"middle",insets:0,
  wrap:"square",autoFit:"none"
});
const pres=Presentation.create({slideSize:{width:1280,height:720}});
const master=pres.masters.add("수주심의");
const body=pres.layouts.add("물량 검토");body.setParentLayoutId(master.id);
const cover=pres.layouts.add("사업명");cover.setParentLayoutId(pres.masters.add("표지").id);
function slot(layout,name,type,index,position,format){
  const p=layout.placeholders.add({name,type,index,position,geometry:"textbox",text:name});
  p.text.style=format;
  for(let level=0;level<10;level++)p.levelsStyles.push({level,paragraphStyle:{bulletCharacter:"",marginLeft:0,indent:0,tabStops:[]}});
  return (page,text)=>page.placeholders.add({index,type,name,text});
}
const title=slot(body,"Title","title",0,box(64,36,1152,65),style(32,ink,true));
const subtitle=slot(body,"Subtitle","subtitle",1,box(66,110,1150,66),{...style(17,muted),verticalAlignment:"top"});
const footer=slot(body,"Source","body",2,box(66,654,1070,39),{...style(10.5,muted),italic:true});
const num=master.shapes.add({proto:{id:randomUUID(),type:1,name:"Page number",paragraphs:[{runs:[{text:"1",fieldType:"slidenum"}]}],children:[],levelsStyles:[],effects:[],citations:[]}});
num.position=box(1150,654,62,39);num.text.style=style(11,teal,true,"right");
function text(s,name,str,pos,format){
  const obj=s.shapes.add({name,geometry:"textbox",position:pos,fill:"none",line:{style:"solid",fill:"none",width:0}});
  obj.text=str;obj.text.style=format;
}
function notes(slide,cue,src){
  const para=t=>({bulletCharacter:"•",marginLeft:228600,indent:-114300,runs:[t]});
  slide.speakerNotes.text=[{runs:[{run:"Notes",textStyle:{bold:true}}]},para(cue),{runs:[]},{runs:[]},
    {runs:[{run:"Sources",textStyle:{bold:true}}]},para(d.drawing+"  "+d.time),para(src)];
}
const source="자료  "+r.name+" 도면 분석    "+d.time.slice(0,10)+(d.filtered||d.scope!=="model"?"    선택 범위 기준":"");
function page(heading,sub,note,cue,src){
  if(!heading || !sub)throw Error("Missing title or subtitle");
  const s=pres.slides.add({layoutId:body.id});s.background.fill=white;
  title(s,heading);subtitle(s,sub);footer(s,source+"    "+note);
  notes(s,cue,src);return s;
}
function table(s,headers,values,widths,alignments,total=false){
  const rows=[headers,...values], H=Math.min(75,Math.floor(436/rows.length));
  const t=s.tables.add({rows:rows.length,columns:headers.length,left:66,top:190,width:1148,height:H*rows.length,columnWidths:widths,values:rows});
  t.borders.assign({style:"solid",fill:"#D5E0E6",width:1});
  for(const [i,row] of rows.entries()){
    t.rows[i].height=H;
    for(const [j,v] of row.entries()){
      const last=total&&i===rows.length-1;
      const c=t.getCell(i,j);
      c.fill=i===0?ink:last?"#DCF1EB":i%2===0?"#F0F5F7":white;
      const chars=Array.from(String(v)).reduce((n,x)=>n+(/[\u1100-\uffff]/.test(x)?1:.58),0);
      const size=Math.min(17,Math.floor(1.5*(widths[j]-28)/Math.max(1,chars))/2);
      if(size<11)throw Error("Shorten display names for the review tables");
      c.text.style={...style(size,i===0?white:last?teal:ink,i===0||last,alignments[j]||"right"),insets:{left:12,right:12,top:3,bottom:3}};
    }
  }
}
function chunks(items,count,callback){
  const total=Math.ceil(items.length/count);
  for(let i=0;i<total;i++)callback(items.slice(i*count,(i+1)*count),total>1?"  ("+(i+1)+"/"+total+")":"");
}
const coverHeading=slot(cover,"Title","title",0,box(77,181,1120,185),style(d.title.length>26?34:44,white,true));
const front=pres.slides.add({layoutId:cover.id});front.background.fill="#102F46";
coverHeading(front,d.title);
text(front,"Purpose",d.budget?(d.budget.scenario==="example"?"가상 단가를 적용한 공구별 손익과 철도 선형 검토":"공구별 예상 손익과 철도 선형 검토"):"철도 선형과 공구별 물량 검토",box(80,378,1110,64),style(23,"#AEECDB",true));
text(front,"Audience","HJ중공업 토목영업팀",box(80,553,900,48),style(17,white));
text(front,"Date",d.time.slice(0,10).replaceAll("-",". "),box(80,608,900,39),{...style(14,"#BBD2DE"),italic:true});
notes(front,"어떤 구간과 물량이 이번 검토 범위에 들어가는지 먼저 확인합니다.","도면에서 확인한 기하와 지정한 공구 및 구조물 구간을 기준으로 합니다.");
const money=v=>(v/1e8).toLocaleString("ko-KR",{minimumFractionDigits:2,maximumFractionDigits:2});
const margin=v=>(100*v).toFixed(2)+"%";
if(d.stage8){
 const a=d.stage8;
 const flags=a.conditions.filter(r=>r.status!=="충족").map(r=>r.item);
 const q=page("참여 사전 검토   /   "+a.status,
   a.agency+" 심사 조건은 "+a.award+"입니다. 당사 기준 이익은 "+money(a.profit)+"억원, 수익률은 "+margin(a.margin)+"입니다.",
   "기존 평균 차입 가정은 뒤쪽 비교 자료에 별도 표시했습니다. 세부 근거는 참여 판단표에 있습니다.",
   "추가 확인 항목을 점검한 후 위원회에서 의견을 작성합니다.","decision.xlsx / 참여 판단, 심사 기준, 손익 비교");
 const parts=[["심의 전 확인",a.pending+"건"],["최저 수익률",margin(a.low)],["최대 조달 필요액",money(a.peak)+"억원"]];
 for(let i=0;i<flags.length;i+=5)parts.push([i?"추가 확인":"검토할 항목",flags.slice(i,i+5).join("  ·  ")]);
 table(q,["항목","검토 결과"],parts,[280,868],["left","left"]);
 chunks(a.cases,6,(arr,no)=>{
   const j=page("월별 차입잔액과 원가 변동"+no,"차입 실적 입력 "+a.observed+"개월과 이후 예측을 반영했습니다. 금액 단위는 억원입니다.",
     "당사 기준이며 연장비와 재료비 보전액을 반영했습니다. 시나리오별 조달 한도와 월별 미조달액을 확인하세요.",
     "원자재 가격과 공기 지연을 함께 검토합니다.","decision.xlsx / 손익 비교, 차입 원장, 자재 노출");
   table(j,["조건","추가 재료비","지연 개월","금융비","최대 조달","이익","수익률"],
    arr.map(x=>[x.name,money(x.material),String(x.delay),money(x.finance),money(x.peak),money(x.profit),margin(x.margin)]),
    [390,148,110,122,132,124,122],["left"]);
 });
}
const fin=d.consortium;
if(fin){
 const ours=fin.ours,overall=fin.project;
 const tag=d.budget.scenario==="example"?"가상 조건":"입력 조건";
 const subtitle=(d.revision!=null?"   /   단가 반영 "+d.revision+"회":"");
 const f=page((d.stage8?"평균 차입 가정에서 ":"")+ours.name+"의 조정 수익률은 "+margin(ours.margin)+"입니다",
   "물가변동과 금융비용을 반영한 "+ours.name+" 예상이익은 "+money(ours.profit_won)+"억원입니다"+subtitle,
   tag+" 기준입니다. 공구별 지분을 적용했으며 수익률의 분모는 각 구성사의 조정 공사비입니다.",
   "구성사마다 공구별 지분과 금융조건이 다르므로 전체 수익률과 다를 수 있습니다.",fin.basis+" / 지분 손익 및 구성사 손익 시트.");
 const row=v=>[v.name||"전체",money(v.revenue_won),money(v.cost_won),money(v.profit_won),v.margin==null?"해당 없음":margin(v.margin)];
 table(f,["구성사","조정 공사비 (억원)","총원가 (억원)","이익 (억원)","수익률"],[...d.members.map(row),row(overall)],[208,262,232,234,212],["left"],true);
 const b=page(ours.name+"의 이익 변동 내역",
   "당초 예상이익 "+money(ours.baseline_profit)+"억원에서 물가변동과 금융비용을 반영했습니다",
   "물가 보전액은 입력한 보전율을 적용한 가정값입니다. 금융비용은 단리 이자와 일회성 수수료의 합계입니다.",
   "발주처의 실제 조정 요건과 기성 수령 일정은 계약서에서 따로 확인합니다.",fin.basis+" / 구성사 손익 시트.");
 const effects=[["기초 예상이익",v=>v.baseline_profit],["원가 물가변동 효과",v=>-v.rise],["공사비 조정 효과",v=>v.refund],["차입 이자",v=>-v.interest],["금융 수수료",v=>-v.charge],["최종 예상이익",v=>v.profit_won]];
 table(b,["구분",ours.name+" (억원)","공동수급체 전체 (억원)"],effects.map(([n,fn])=>[n,money(fn(ours)),money(fn(overall))]),[390,323,435],["left"],true);
 const a=d.ourTerms;
 const h=page(ours.name+"의 공구별 지분과 자금 조건",
   "평균 차입액은 "+money(ours.debt)+"억원이고 금융비용은 "+money(ours.financing)+"억원입니다",
   "물가율은 기간 전체에 대한 누적 변동률입니다. 대상률은 당초 원가 중 물가변동의 영향을 받는 비율입니다.",
   "공구별 원가와 공사비에 동일 지분을 적용했습니다. 원 단위 반올림 차이는 마지막 참여사에 배정됩니다.",fin.basis+" / 지분 손익 시트.");
 table(h,["공구","지분","누적 물가율","대상률","보전율","조정 이익 (억원)"],
   a.map(v=>[v.lot,margin(v.share),margin(v.inflation),margin(v.exposure),margin(v.recovery),money(v.profit_won)]),
   [155,155,199,178,174,287],["left"]);
 if(a.length<=4)text(h,"Borrowing","차입률 "+margin(a[0].borrow)+"   /   연이율 "+margin(a[0].annual)+"   /   "+fmt(a[0].months)+"개월   /   수수료율 "+margin(a[0].fee),box(68,575,1130,48),style(17,teal,true));
}
if(d.cash_summary){
 const v=d.cash_summary,cf=d.cash_months;
 const h=page(v.peak_won?"최대 자금 부족액은 "+money(v.peak_won)+"억원입니다":"월말 자금 부족이 없습니다",
  v.start+"부터 "+v.end+"까지 당사 현금흐름을 계산했습니다"+(v.peak_month?"   /   자금 부족이 가장 큰 달은 "+v.peak_month+"입니다":""),
  "기초 가용액 "+money(v.opening)+"억원. 월말 기준이며 차입금 유입과 원금 상환은 제외했습니다.",
  "기성 대금 회수일과 원가 지급일을 확인하고 필요한 차입 한도를 검토합니다.",v.basis);
 table(h,["당사 자금 항목","금액 (억원)","계산 근거"],[
   ["기성 등 총입금",money(v.receipts),"유보금 반환 포함"],
   ["원가 지급",money(v.cost_won),"물가변동 반영"],
   ["금융비용",money(v.finance_won),"이자와 일회 수수료"],
   ["최대 부족액",money(v.peak_won),v.peak_month||"부족 없음"],
   ["최종 잔액",money(v.final_won),v.recovery?"자금 부족 해소 "+v.recovery:v.peak_won?"기간 내 미해소":"전 기간 잔액 0 이상"]
 ],[340,290,518],["left","right","left"],true);
 let indices=new Set([0,v.months-1,cf.length-1]);
 cf.forEach((x,i)=>{if(x.returned||x.month===v.peak_month||x.month===v.recovery)indices.add(i)});
 const rows=cf.length<=21?cf:cf.filter((_,i)=>indices.has(i));
 chunks(rows,7,(arr,tag)=>{
   const s=page("당사 월별 현금흐름"+tag,
    "기성 회수 시차 "+(v.collection_min===v.collection_max?v.collection_min:v.collection_min+"~"+v.collection_max)+"개월, 유보율 "+margin(v.hold)+"를 적용했습니다",
    "단위는 억원입니다. "+(cf.length>21?"주요 월만 표시했습니다. ":"")+"전체 월별 계산은 Excel 월별 현금흐름 시트에서 확인할 수 있습니다.",
    "공정률과 지출률을 구분합니다. 회수 지연 구간에서 누적 자금 부족이 발생하는지 확인합니다.",v.basis);
   table(s,["예상월","누적 공정률","총입금","지급액","순현금","월말 잔액"],arr.map(x=>[x.month,margin(x.progress_total),money(x.receipts),money(x.expense+x.interest+x.fee),money(x.net),money(x.balance)]),[174,202,185,187,185,215],["left"]);
 });
}
if(d.bid_summary){
 const b=d.bid_summary,goal=margin(b.goal),rate=v=>(v*100).toFixed(4)+"%",percent=v=>v==null?"해당 없음":margin(v);
 const s=page(b.feasible?"목표를 충족하는 최소 투찰액은 "+money(b.combined_min)+"억원입니다":"입력 범위에서 목표 달성이 어렵습니다",
  "당사와 전체 목표수익률은 "+goal+"입니다. "+b.reference_name+" "+money(b.reference)+"억원을 기준으로 계산했습니다",
  "부가세 제외. 공구별 도급액 비중, 물가 보전과 총원가를 고정했습니다. 투찰 단위는 "+fmt(b.step)+"원입니다.",
  "반올림한 표시 금액과 실제 투찰 하한을 구분합니다. 공고문상 제한을 확인합니다.",b.basis);
 table(s,["검토 항목","대상","투찰액 (원)","입찰률","전체 수익률","당사 수익률"],d.bid_points.map(z=>[z.kind,z.subject,fmt(z.bid_won),rate(z.rate),percent(z.project_margin),percent(z.our_margin)]),[178,112,274,190,197,197],["left","left"]);
 text(s,"Target",b.feasible?"입력 범위 내 최소 투찰액   "+fmt(b.combined_min)+"원    /    입찰률 "+rate(b.candidate.rate):"필요한 투찰액이 입력 상한을 초과합니다.",box(66,574,1148,48),style(17,teal,true));
 const perPage=Math.ceil(d.bid_scenarios.length/Math.ceil(d.bid_scenarios.length/7));
 chunks(d.bid_scenarios,perPage,(arr,tag)=>{
  const p=page("입찰률별 예상 손익"+tag,"전체와 당사의 이익률은 각각 물가 보전액을 더한 조정 공사비를 기준으로 합니다",
   "단위는 억원입니다. 범위는 입력한 투찰 상하한이며, 낙찰 가능성은 별도 검토합니다.",
   "입찰률은 기준금액에 적용한 뒤 지정한 투찰 단위로 반올림합니다.",b.basis);
  table(p,["입찰률","투찰액","전체 이익","당사 이익","당사 수익률","입력 범위"],arr.map(x=>[percent(x.input_rate),money(x.bid_won),money(x.project_profit),money(x.our_profit),percent(x.our_margin),x.permitted?"범위 내":"범위 밖"]),[168,198,203,195,211,173],["left"]);
 });
}
if(d.budget){
 const b=d.budget,tag=b.scenario==="example"?"가상 단가":"입력 단가";
 const scope=tag+" · 부가세 제외 · "+(b.structures?"공구 물량과 구조물 연장":"공구 물량")+(b.partial?" · 일부 물량 제외":"");
 const f=page((fin?"조정 전 전체 수익률은 ":"예상수익률은 ")+margin(b.margin)+"입니다",
  "공사비 "+money(b.revenue_won)+"억원에서 실행원가 "+money(b.cost_won)+"억원을 빼면 예상이익은 "+money(b.profit_won)+"억원입니다",
  scope+" 기준입니다. 예상수익률은 예상이익을 공사비로 나눈 값입니다.",
  "공구별 수익률 차이와 산출에서 빠진 공종을 검토합니다. 공사비와 원가는 원 단위로 계산한 뒤 억원으로 표시했습니다.",
  b.basis+" / 공사비 내역과 공구 손익 시트. 직접비에 간접비, 고정비를 더했습니다.");
 const row=v=>[v.lot||"전체",money(v.revenue_won),money(v.cost_won),money(v.profit_won),margin(v.margin)];
 table(f,["공구","공사비 (억원)","실행원가 (억원)","예상이익 (억원)","수익률"],[...d.finance.map(row),row(b)],[190,235,250,250,223],["left"],true);
 const costs=page(fin?"조정 전 실행원가 구성":"실행원가 구성",
   "직접비 "+money(b.direct_won)+"억원, 간접비 "+money(b.indirect_won)+"억원, 고정비 "+money(b.fixed_won)+"억원을 반영했습니다",
   scope+" 기준입니다. 간접비는 공구별 직접비에 간접비율을 곱한 값입니다.",
   "고정비가 직접비와 겹치지 않는지 확인합니다.",b.basis+" / 공구 손익 및 수주 손익 시트.");
 const cr=v=>[v.lot||"전체",money(v.direct_won),v.indirect_rate==null?"":margin(v.indirect_rate),money(v.indirect_won),money(v.fixed_won),money(v.cost_won)];
 table(costs,["공구","직접비 (억원)","간접비율","간접비 (억원)","고정비 (억원)","원가 (억원)"],
   [...d.finance.map(cr),cr(b)],[171,208,151,210,204,204],["left"],true);
 if(d.scenarios.length>1)chunks(d.scenarios,7,(rows,suffix)=>{
   const h=b.cost_won>0?(b.profit_won>=0?"실행원가가 "+margin(b.profit_won/b.cost_won)+" 오르면":"실행원가가 "+margin(-b.profit_won/b.cost_won)+" 내려가면")+" 손익분기점에 도달합니다":"실행원가가 0원이므로 손익분기 변동률을 표시하지 않았습니다";
   const pg=page((fin?"조정 전 원가 민감도":"실행원가 변동에 따른 손익")+suffix,h,scope+" 기준입니다. 공사비를 고정하고 실행원가 총액만 조정했습니다.",
   "수익률과 원가 변동률의 분모는 각각 공사비와 실행원가입니다.",b.basis+" / 원가 민감도 시트.");
   table(pg,["원가 변동률","공사비 (억원)","실행원가 (억원)","예상이익 (억원)","수익률"],
     rows.map(v=>[(v.change>0?"+":"")+margin(v.change),money(v.revenue_won),money(v.cost_won),money(v.profit_won),margin(v.margin)]),
     [205,231,256,245,211],["right"]);
 });
}
const s=page("중심선 총연장은 "+fmt(r.length_m)+"m입니다",
 "직선 "+fmt(r.straight_m)+"m와 원곡선 "+fmt(r.curve_m)+"m를 지정한 순서대로 연결했습니다",
 d.profile?"원도면의 평면 중심선입니다. 완화곡선 분석 구간은 원래 연장에 포함됩니다.":"수평면 기준이며 종단과 완화곡선은 별도로 검토해야 합니다.",
 "공구 경계 측점을 확인하고, 최소 곡선 반경이 나타나는 구간을 선형표에서 대조합니다.",
 "공구 연장 및 철도 선형 시트. 연장은 도면 원단위에 "+String(d.scale)+"을 곱해 m로 환산했습니다.");
const bytes=await fs.readFile("rail.png");
s.images.add({blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),contentType:"image/png",
    fit:"contain",alt:"측점과 공구 경계를 표시한 철도 노선 개략도",position:box(66,184,764,429.75)});
for(const [i,[a,b]] of [["공구 배정 구간",fmt(r.length_m-r.unassigned_lot_m)+" m"],["최소 곡선 반경",r.min_radius_m==null?"해당 없음":fmt(r.min_radius_m)+" m"],["측점 수",fmt(r.stations)+"개"]].entries()){
  text(s,"Measure "+i,a,box(873,196+141*i,336,39),style(16,muted));
  text(s,"Value "+i,b,box(873,236+141*i,342,62),style(27,teal,true));
}
const groups=d.alignment;
const largest=groups.reduce((a,b)=>a.length_m>=b.length_m?a:b);
const sub=r.unassigned_lot_m>0?"공구 경계를 확인하지 못한 "+fmt(r.unassigned_lot_m)+"m는 미배정으로 표시했습니다":
   (largest.lot||"미배정")+"의 연장은 "+fmt(largest.length_m)+"m로 전체의 "+pct(largest.length_m/r.length_m)+"입니다";
const p=page("공구별 직선과 곡선 연장",sub,"비중은 전체 중심선 연장 대비 값입니다.",
    "공구별 곡선 구간이 서로 다른 만큼 선형표와 함께 검토합니다.","공구 연장 시트. 전체 연장과 배정 구간의 합계를 대조했습니다.");
table(p,["공구","직선 (m)","곡선 (m)","연장 (m)","비중"],
 [...groups.map(z=>[z.lot||"미배정",fmt(z.straight_m),fmt(z.curve_m),fmt(z.length_m),pct(z.length_m/r.length_m)]),
 ["전체",fmt(r.straight_m),fmt(r.curve_m),fmt(r.length_m),"100.0%"]],[260,210,210,260,208],["left"],true);
const detail=groups.flatMap(g=>g.structures.map(v=>[g.lot||"미배정",v.name||"미분류",fmt(v.length_m),pct(v.length_m/g.length_m)]));
const categorySums=new Map();
for(const g of groups)for(const v of g.structures)categorySums.set(v.name,(categorySums.get(v.name)||0)+v.length_m);
const categorySummary=[...categorySums].map(([n,v])=>(n||"미분류")+" "+fmt(v)+"m").join(", ");
chunks(detail,7,(rows,ending)=>{
 const page4=page("구조물별 연장과 공구 내 비중"+ending,
   r.unclassified_m>0?"구조물 구분을 확인하지 못한 "+fmt(r.unclassified_m)+"m는 미분류로 남겼습니다":categorySummary.length<=57?"전 구간 합계    "+categorySummary:"구조물 구간과 공구 경계에 맞춰 연장을 나눴습니다",
   "비중은 해당 공구의 중심선 연장 대비 값입니다.","한 구조물이 두 공구에 걸친 경우 양쪽 공구의 연장을 함께 확인합니다.","구간 분할 및 구조물 연장 시트.");
 table(page4,["공구","구조물 구분","연장 (m)","공구 내 비중"],rows,[246,371,275,256],["left","left"]);
});
chunks(d.segments,7,(seg,ending)=>{
 const pg=page("중심선 구간과 곡선 반경"+ending,
  r.kink_count+r.gap_count===0?"모든 구간에서 끝점과 접선 방향이 허용오차 안에서 일치합니다":"접선 방향이 달라지는 연결점은 "+r.kink_count+"곳이며, 허용오차 안에서 간격이 남은 연결점은 "+r.gap_count+"곳입니다",
  "측점은 시작 측점에 구간 길이를 더한 값입니다. 직선에는 반경을 표시하지 않았습니다.",
  "방향이 바뀌는 위치에서 평면 선형 및 시종점 좌표를 대조합니다.","철도 선형 및 철도 측점 시트.");
 table(pg,["구간","선형","시점 (m)","종점 (m)","연장 (m)","반경 (m)"],
  seg.map(x=>[String(x.index),x.turn,fmt(x.from_m),fmt(x.to_m),fmt(x.length_m),x.radius_m==null?"":fmt(x.radius_m)]),
  [106,175,225,225,221,196],["center","left"]);
});
if(d.profile){
 const v=d.profile;
 const z=page("종단 계획고와 캔트 변화",
    "최고 계획고는 "+fmt(v.highest.value)+"m, 최저 계획고는 "+fmt(v.lowest.value)+"m이며 최대 절대 기울기는 "+fmt(v.max_grade_permille)+"‰입니다",
    "종단 교점과 설정 캔트 표를 사용했습니다. 수평 측점과 원도면의 평면 좌표는 유지했습니다.",
    "곡선의 고점과 저점 위치, 캔트 방향 변경부를 확인합니다.",v.basis+" / 종단 선형 및 종단과 캔트 시트.");
 const pic=await fs.readFile("profile.png");
 z.images.add({blob:pic.buffer.slice(pic.byteOffset,pic.byteOffset+pic.byteLength),contentType:"image/png",fit:"contain",alt:"측점별 종단 계획고와 설정·평형 캔트",position:box(66,175,1148,470.68)});
 const g=page("종단선형과 캔트 분석",
    "속도 "+fmt(v.speed_kmh)+"km/h와 평형캔트 계수 "+fmt(v.cant_factor)+"을 적용했습니다",
    "일정 속도로 계산한 값입니다. 적용 기준과 허용 한도는 별도로 검토해야 합니다.",
    "계획고는 입력한 교점과 대칭 포물선에서 산출합니다. 부족과 초과 캔트의 최대 발생 위치를 확인합니다.",v.basis+" / 선형 요약 시트.");
 table(g,["항목","분석값","측점 또는 산출 기준"],[
    ["최고 계획고",fmt(v.highest.value)+" m",fmt(v.highest.station_m)+" m"],
    ["최저 계획고",fmt(v.lowest.value)+" m",fmt(v.lowest.station_m)+" m"],
    ["경사장",fmt(v.slope_length_m)+" m","종곡선 "+v.vertical_curves+"개를 포함한 연장"],
    ["최대 설정 캔트 절댓값",fmt(v.max_cant_mm)+" mm","전 구간 최대"],
    ["최대 부족 캔트",fmt(v.max_deficiency.value)+" mm",fmt(v.max_deficiency.station_m)+" m"],
    ["최대 초과 캔트",fmt(v.max_excess.value)+" mm",fmt(v.max_excess.station_m)+" m"],
    ["캔트 변화율 절댓값",fmt(v.max_cant_rate_mm_s)+" mm/s","설정 캔트의 초당 변화량 최댓값"]
 ],[326,282,540],["left","right","left"]);
 chunks(d.transitions,7,(rows,suffix)=>{
   const pg=page("완화곡선의 선형 곡률 분석"+suffix,
      "완화구간은 "+v.transitions+"개, 총 "+fmt(v.transition_length_m)+"m이며 곡률이 불연속인 지점은 "+v.curvature_jumps+"곳입니다",
      "좌곡선은 양수, 우곡선은 음수입니다. 반경은 m 단위이며 회전각 차이는 원래 선형과 비교한 값입니다.",
      "완화구간의 측점 길이는 전체 노선에 다시 더하지 않습니다. 별도 좌표 설계가 필요합니다.",v.basis+" / 완화곡선 시트.");
   const rad=n=>n?fmt(n):"직선";
   table(pg,["시점 (m)","종점 (m)","반경 변화","길이 (m)","A (m)","회전각 차이 (°)"],
      rows.map(t=>[fmt(t.from_m),fmt(t.to_m),rad(t.start_radius_m)+" → "+rad(t.end_radius_m),fmt(t.length_m),fmt(t.A_m),fmt(t.delta_deg)]),
      [170,173,248,159,152,246],["right","right","center"]);
 });
}
if(d.checks_design){
 const v=d.checks_design,counts=v.counts;
 const check=page("철도 설계기준 예비 검토",
   "선정 항목 "+v.checked+"건 중 충족 "+(counts["충족"]||0)+"건, 미충족 "+(counts["미충족"]||0)+"건, 확인 필요 "+(counts["확인 필요"]||0)+"건입니다",
   "국토교통부고시 제2025-244호 제6~11조 중 선정 항목입니다. 전체 판정에는 원설계와 적용 조건 확인이 필요합니다.",
   "확인되지 않은 조건은 충족으로 처리하지 않았습니다. 적용판과 예외 사유를 먼저 대조합니다.",v.source+" / 기준 검토 시트");
 table(check,["대조 조건","입력 또는 결과"],[
    ["대상","일반 신설 본선"+(v.scope==="ordinary_new_main"?"":" 외 구간")],
    ["도상과 용도",(v.track==="ballast"?"자갈도상":"콘크리트도상")+" · "+({mixed:"여객·화물 혼용",passenger:"여객 전용",emu:"전기동차 전용"})[v.service]],
    ["설계속도",fmt(v.design_kmh)+" km/h"],["저속 열차",v.slowest_kmh==null?"미확인":fmt(v.slowest_kmh)+" km/h"],
    ["설계표 입력",d.read_count?"도면에서 판독한 셀 "+d.read_count+"개":"별도 확인한 입력표"]
 ],[404,744],["left","left"]);
 chunks(d.design_flags,7,(items,suffix)=>{
   const flags=page("설계 검토가 필요한 항목"+suffix,
     "미충족 구간은 원설계와 대조하고 미확인 항목은 적용 근거를 확인해야 합니다",
     "측점은 종단교점 또는 검토 구간의 시작 위치입니다. 상세 수치와 근거는 Excel 기준 검토 시트에 있습니다.",
     "예외 적용 가능성은 근거 문서와 대조한 후 판단합니다.",v.source+" / 기준 검토 시트");
   table(flags,["조문","항목","측점 (m)","계산·확인값","기준","결과"],
     items.map(t=>[t.article,t.subject,t.station_m==null?"전체":fmt(t.station_m),typeof t.actual==="number"?fmt(t.actual):t.actual||"미확인",t.limit,t.status]),
     [143,230,137,217,251,170],["left","left","right","left","left","center"]);
 });
}
if(d.checks.length){
 const b=d.allocation;
 const p=page("공구 경계에서 나눈 물량",
   "대상 객체 "+b.objects+"개 중 "+b.split_objects+"개가 여러 공구에 걸쳐 있어 총 "+b.assigned+"건으로 나눠 집계했습니다",
   "공유선은 경계와 일치하는 부분입니다. 공유선 수량과 공구 밖 잔량은 합계에서 제외했습니다.",
   "원수량에서 공구 배정량, 공구 밖, 공유선 수량을 빼서 오차를 확인합니다.","분할 검산과 물량 근거 시트. 측정 가능한 객체의 단위별 합계.");
 table(p,["단위","분할 전","공구 배정","공구 밖","공유선","잔차"],
   d.checks.map(t=>[t.unit,fmt(t.original),fmt(t.assigned),fmt(t.outside),fmt(t.border),fmt(t.original-t.assigned-t.outside-t.border)]),
   [160,217,213,195,183,180],["center"]);
 text(p,"Allocation policy","같은 객체라도 공구가 다르면 각 공구에 해당하는 길이 또는 면적만 반영했습니다.",box(68,473,1130,66),style(18,teal,true));
}
const itemSums=new Map();
for(const v of d.lots){
  const key=JSON.stringify([v.item,v.unit]);
  itemSums.set(key,(itemSums.get(key)||0)+v.total);
}
const summary=[...itemSums].map(([k,v])=>{const [n,u]=JSON.parse(k);return n+" "+fmt(v)+u}).join(", ");
chunks(d.lots,7,(rows,ending)=>{
 const pg=page("공구별 주요 물량"+ending,
  summary.length<=57?"전체 공구 합계    "+summary:"공종별로 측정 단위를 구분해 집계했습니다. 중심선 연장과 별도로 검토합니다",
  d.checks.length?"경계에 걸친 객체는 공구별로 나누어 셌습니다.":"객체 수는 산출에 반영한 도면 객체의 개수입니다.","물량 근거 시트에서 블록과 외부참조의 삽입 경로를 확인합니다.","공구 물량 및 물량 근거 시트.");
 table(pg,["공구","공종","단위","물량","객체 수"],rows.map(z=>[z.lot,z.item,z.unit,fmt(z.total),String(z.count)]),[220,359,135,248,186],["left","left","center"]);
});
const issues=d.issues,sc=d.sources;
const caution=d.reference_mode==="none"?"참조 내부 물량은 제외했습니다":d.reference_mode==="blocks"?"블록을 반영하고 외부참조는 제외했습니다":"불러온 블록과 외부참조의 전체 정의를 기준으로 계산했습니다";
const qa=page("물량 산출 범위와 확인 사항",caution,
    "숨김과 잘림은 반영하지 않습니다. 중복 후보는 검토 전까지 합계에 포함합니다.",
    "규칙이 충돌하는 항목의 담당 공구와, 아직 분류하지 않은 객체의 포함 여부를 결정합니다.",
    "참조 삽입, 물량 근거, 배정 규칙 및 배정 확인 시트. 계산 시각 "+d.time);
table(qa,["검토 항목","건수","처리 기준"],[
 [d.checks.length?"공구별 배정 건수":"물량에 반영한 객체",String(d.assigned),"모형 "+(sc.model||0)+"개, 블록 "+(sc.block||0)+"개, 외부참조 "+(sc.xref||0)+"개"],
 ["공종 미배정",String(d.unmapped),"중심선 "+d.unmapped_rail+"개와 기타 "+(d.unmapped-d.unmapped_rail)+"개를 물량에서 제외"],
 ["규칙 충돌 및 측정 불가",String((issues.CONFLICT||0)+(issues.UNMEASURED||0)),"물량에서 제외하고 배정 규칙을 재검토"],
 ["중복 후보",String(issues.DUPLICATE_CANDIDATE||0),"도면의 동일 형상과 경로를 대조"],
 ["참조 내부 산출 제외",String(d.reference_issues),"미지원 형상과 참조 상태를 확인"],
 ["배정 결과가 없는 규칙",String(d.unused),"공구와 레이어 이름을 재확인"]
],[335,134,679],["left","right","left"]);
await (await PresentationFile.exportPptx(pres)).save("review.pptx");
const saved=await PresentationFile.importPptx(await FileBlob.load("review.pptx"));
if(saved.slides.items.length!==pres.slides.items.length)throw Error("Page mismatch");
for(const [i,slide] of saved.slides.items.entries()){
 const png=await saved.export({slide,format:"png",scale:1.5});
 await fs.writeFile("page-"+String(i+1).padStart(3,"0")+".png",new Uint8Array(await png.arrayBuffer()));
}
