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
  if(/[.]$/.test(heading)||/[.]$/.test(sub))throw Error("heading punctuation");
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
text(front,"Purpose","철도 선형과 공구별 물량 검토",box(80,378,1110,64),style(23,"#AEECDB",true));
text(front,"Audience","HJ중공업 토목영업팀",box(80,553,900,48),style(17,white));
text(front,"Date",d.time.slice(0,10).replaceAll("-",". "),box(80,608,900,39),{...style(14,"#BBD2DE"),italic:true});
notes(front,"어떤 구간과 물량이 이번 검토 범위에 들어가는지 먼저 확인합니다.","도면에서 확인한 기하와 지정한 공구 및 구조물 구간을 기준으로 합니다.");
const s=page("중심선 총연장은 "+fmt(r.length_m)+"m입니다",
 "직선 "+fmt(r.straight_m)+"m와 원곡선 "+fmt(r.curve_m)+"m를 지정한 순서대로 연결했습니다",
 "수평면 기준이며 종단과 완화곡선은 별도로 검토해야 합니다.",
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
const itemSums=new Map();
for(const v of d.lots){
  const key=JSON.stringify([v.item,v.unit]);
  itemSums.set(key,(itemSums.get(key)||0)+v.total);
}
const summary=[...itemSums].map(([k,v])=>{const [n,u]=JSON.parse(k);return n+" "+fmt(v)+u}).join(", ");
chunks(d.lots,7,(rows,ending)=>{
 const pg=page("공구별 주요 물량"+ending,
  summary.length<=57?"전체 공구 합계    "+summary:"공종별로 측정 단위를 구분해 집계했습니다. 중심선 연장과 별도로 검토합니다",
  "객체 수는 산출에 반영한 도면 객체의 개수입니다.","물량 근거 시트에서 블록과 외부참조의 삽입 경로를 확인합니다.","공구 물량 및 물량 근거 시트.");
 table(pg,["공구","공종","단위","물량","객체 수"],rows.map(z=>[z.lot,z.item,z.unit,fmt(z.total),String(z.count)]),[220,359,135,248,186],["left","left","center"]);
});
const issues=d.issues,sc=d.sources;
const caution=d.reference_mode==="none"?"참조 내부 물량은 제외했습니다":d.reference_mode==="blocks"?"블록을 반영하고 외부참조는 제외했습니다":"불러온 블록과 외부참조의 전체 정의를 기준으로 계산했습니다";
const qa=page("물량 산출 범위와 확인 사항",caution,
    "숨김과 잘림은 반영하지 않습니다. 중복 후보는 검토 전까지 합계에 포함합니다.",
    "규칙이 충돌하는 항목의 담당 공구와, 아직 분류하지 않은 객체의 포함 여부를 결정합니다.",
    "참조 삽입, 물량 근거, 배정 규칙 및 배정 확인 시트. 계산 시각 "+d.time);
table(qa,["검토 항목","건수","처리 기준"],[
 ["물량에 반영한 객체",String(d.assigned),"모형 "+(sc.model||0)+"개, 블록 "+(sc.block||0)+"개, 외부참조 "+(sc.xref||0)+"개"],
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
