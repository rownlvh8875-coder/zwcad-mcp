// Fixed local export. The client passes UTF-8 data over stdin, never executable source.
import fs from "node:fs/promises";
import { Workbook, FileBlob, SpreadsheetFile } from "@oai/artifact-tool";
let input="";
for await(const part of process.stdin) input+=part.toString("ascii");
const d=JSON.parse(input);
const wb=Workbook.create({defaultFont:"Helvetica Neue"});
const font="Helvetica Neue",navy="#163851",teal="#006A73";
const tables=[...d.tables.slice(1),d.tables[0]];
const sheets=new Map(tables.map(t=>[t.name,wb.worksheets.add(t.name)]));
const col=i=>String.fromCharCode(66+i);
const n=d.tables[0].rows.length+6;
const ranges=[];
const rank=n=>["공구 물량","공사비 내역","공구 손익","수주 손익","원가 민감도","지분 손익","구성사 손익","자금 조건","월별 현금흐름","투찰 조건","투찰 역산","입찰률 분석"].indexOf(n);
const endOf=n=>6+tables.find(v=>v.name===n).rows.length;
const span=(n,c)=>"'"+n+"'!$"+c+"$7:$"+c+"$"+endOf(n);
for(const t of [d.tables[0],...tables.slice(0,-1).sort((a,b)=>rank(a.name)-rank(b.name))]){
  const ws=sheets.get(t.name),end=6+t.rows.length,last=col(t.header.length-1);
  const r=a=>ws.getRange(a);
  ws.showGridLines=false;
  r("A1:A"+end).format.columnWidth=2;
  const all=r("B2:"+last+end);
  all.format.font={name:font,size:10,color:"#20384B"};
  all.format.verticalAlignment="center";
  all.format.rowHeight=21;
  const title={"객체":"도면 객체별 측정값","증감":"설계 변경 비교","변경":"설계 변경 비교","순면적":"사업구역 순면적 산출","측점":"노선 측점 및 이격 좌표","순면적 증감":"사업구역 순면적 증감 비교"};
  r("B2").values=[[title[t.name]||(t.note?t.name+" 검토":"도면 물량 집계")]];
  r("B2").format.font={name:font,size:14,bold:true,color:navy};
  r("B2:"+last+"2").format.borders={bottom:{style:"thin",color:"#ACC8CF"}};
  r("B2").format.rowHeight=28;
  const stamp=["변경","순면적 증감"].includes(t.name)?d.previous+"   →   "+d.source:d.source+"    /    "+d.time;
  r("B3").values=[[t.name+(t.note?"    /    "+stamp:"")]];
  r("B3").format.font={name:font,size:10,bold:true,color:teal};
  const note=t.name==="객체"?"출처  "+d.source+"   /   "+d.time+"   /   기준점은 객체별 시작점, 중심점, 삽입점 또는 문자 위치":
    ["증감","변경"].includes(t.name)?"변경 전  "+d.previous+"    변경 후  "+d.source:
    "삽입 단위 "+d.unit+"   /   도면 원단위 단순합. 중복 및 겹침 미공제. 블록과 외부참조 내부 제외. 빈칸은 측정값 없음.";
  r("B5").values=[[(t.note||note)+(d.filtered?"   /   범위 제한":"")+(d.scope==="preselected"?"   /   사전 선택":"")]];
  r("B5").format.font={name:font,size:10,color:"#475D6F",italic:true};
  r("B6:"+last+"6").values=[t.header];
  if(t.rows.length)r("B7:"+last+end).values=t.rows;
  const widths=t.header.map((h,i)=>{
    const w=Math.max(...[h,...t.rows.map(row=>row[i])].map(v=>typeof v==="string"?v.replace(/[^\x00-\x7F]/g,"aa").length:0));
    const numeric=t.rows.some(row=>typeof row[i]==="number");
    return Math.max(i===0?26:numeric&&t.name!=="측점"?22:16,Math.min(56,w+6));
  });
  widths.forEach((w,i)=>{r(col(i)+"6").format.columnWidth=w});
  if(t.rows.length){
    const tab=ws.tables.add("B6:"+last+end,true,"HJData"+tables.indexOf(t));
    tab.showFilterButton=true;
    if(end>26)ws.freezePanes.freezeRows(6);
    for(let i=0;i<t.rows.length;i++){
      const cells=t.rows[i],height=Math.max(...cells.map((v,j)=>typeof v==="string"?Math.ceil(v.replace(/[^\x00-\x7F]/g,"aa").length/(widths[j]-3)):1));
      if(height>1){const rr=r("B"+(i+7)+":"+last+(i+7));rr.format.wrapText=true;rr.format.rowHeight=Math.min(400,20*height)}
    }
    const numeric={"객체":[3,4,5,8,9],"레이어":[1,2,3,4,5,6,7],"구조물":[1,2,3,4,5,6,7],"증감":[1,2,3,4,5,6,7,8,9],"순면적":[1,2,3,4,5,6,7,8,9,10,13],"측점":[2,3,4,6,7,8,9,10,11,12,14]}[t.name]||[];
    if(t.name==="순면적 증감")numeric.push(2,3,4,5,6,7,8,9,10);
    if(t.note&&!numeric.length)t.header.forEach((h,i)=>{if(t.rows.some(v=>typeof v[i]==="number"))numeric.push(i)});
    for(const i of numeric){
      const rr=r(col(i)+"7:"+col(i)+end);
      rr.format.horizontalAlignment="right";
      rr.setNumberFormat(/수$|수량 증감|원구간/.test(t.header[i])?"#,##0":t.name==="순면적"&&[9,10].includes(i)?"0.00##########":t.name==="측점"||t.name.startsWith("순면적")?"#,##0.000":"#,##0.00");
    }
    if(t.note&&!t.name.startsWith("순면적")&&t.name!=="측점")for(const i of numeric){
      const h=t.header[i];
      r(col(i)+"7:"+col(i)+end).setNumberFormat(/대비$/.test(h)?"0.00%":/수$|번호$|구간$/.test(h)?"#,##0":h==="접속 오차 m"?"0.00000000":"#,##0.000");
    }
    if(t.note)for(const i of numeric){
      const h=t.header[i],target=r(col(i)+"7:"+col(i)+end);
      if(h.endsWith(" 원"))target.setNumberFormat("#,##0;[Red](#,##0);0");
      if(h.endsWith("률")||h.endsWith("율"))target.setNumberFormat("0.00%;[Red](0.00%);0.00%");
      if(h.includes("곡률 1"))target.setNumberFormat("0.00000000");
      if((t.name==="공사비 내역"&&h==="수량")||(t.name==="분할 검산"&&h==="잔차"))target.setNumberFormat("#,##0.000000");
    }
    const edit=addr=>{r(addr).format.fill="#E6F0FF";r(addr).format.font={name:font,color:"#1456A0",bold:true,size:10}};
    const put=(column,j,expr)=>{r(column+j).formulas=[["="+expr]]};
    if(t.name==="공사비 내역")edit("G7:H"+end);
    if(t.name==="공구 손익"&&!sheets.has("연동 정보")){edit("E7:E"+end);edit("G7:G"+end)}
    if(t.name==="원가 민감도"&&!sheets.has("연동 정보"))edit("B7:B"+end);
    if(t.name==="수주 손익"){r("B7:J7").format.fill="#D7F1EB";r("B7:J7").format.font={name:font,size:11,bold:true,color:teal}}
    for(let j=7;j<=end;j++){
      if(t.name==="자금 조건"){
        const k=t.rows[0][6],m="'구성사 손익'!",last=endOf("월별 현금흐름");
        put("I",j,m+"I"+k);put("J",j,m+"D"+k+"+"+m+"E"+k);put("K",j,m+"G"+k);put("L",j,m+"H"+k);
        put("M",j,"MAX("+span("월별 현금흐름","V")+")");
        put("N",j,"'월별 현금흐름'!T"+last);put("O",j,"N7-F7-"+m+"K"+k);
      }
      if(t.name==="월별 현금흐름"){
        const cf="'자금 조건'!",prev=col=>j===7?"0":col+(j-1);
        put("G",j,"SUM(D$7:D"+j+")");put("H",j,"SUM(E$7:E"+j+")");
        const delta=(col,base)=>"ROUND("+col+j+"*"+base+",0)-ROUND("+prev(col)+"*"+base+",0)";
        put("I",j,delta("G",cf+"I7"));
        const held=v=>"ROUND(ROUND("+v+"*"+cf+"I7,0)*"+cf+"D7,0)";
        put("J",j,held("G"+j)+"-"+held(prev("G")));
        put("K",j,"IF(C"+j+"<="+cf+"C7,C"+j+"+F"+j+",0)");
        put("L",j,"I"+j+"-J"+j);
        put("M",j,"SUMIFS($L$7:$L$"+end+",$K$7:$K$"+end+",C"+j+")");
        put("N",j,"IF(C"+j+"="+cf+"E7,ROUND("+cf+"I7*"+cf+"D7,0),0)");
        put("O",j,"M"+j+"+N"+j);put("P",j,delta("H",cf+"J7"));
        const due=v=>"ROUND("+cf+"K7*MIN("+v+","+cf+"G7)/"+cf+"G7,0)";
        put("Q",j,"IF("+cf+"G7=0,0,"+due("C"+j)+"-"+due(prev("C"))+")");
        put("R",j,j===7?cf+"L7":"0");
        put("S",j,"O"+j+"-SUM(P"+j+":R"+j+")");put("T",j,(j===7?cf+"F7":prev("T"))+"+S"+j);
        put("U",j,prev("U")+"+I"+j+"-O"+j);put("V",j,"MAX(0,-T"+j+")");
      }
      if(t.name==="투찰 조건"){
        const k=t.rows[0][6],m="'구성사 손익'!";
        for(const [col,src] of [["I","C"],["K","J"],["M","F"]])put(col,j,"SUM("+span("구성사 손익",src)+")");
        for(const [col,src] of [["J","C"],["L","J"],["N","F"]])put(col,j,m+src+k);
        put("O",j,"MAX(F7,'투찰 역산'!E9,'투찰 역산'!E10)");
        put("P",j,'IF(OR(G7="",G7>=O7),O7,"")');
      }
      if(t.name==="투찰 역산"||t.name==="입찰률 분석"){
        const b="'투찰 조건'!",rev=t.name==="투찰 역산";
        const [v,rate,own,ar,ap,am,or,op,om]=rev?"EFGHIJKLM":"CDEFGHIJK";
        if(rev){
          const us=(j===8||j===10);
          put("D",j,j<9?"0":b+"E7");
          const need="MAX(0,MAX(1,ROUNDUP("+b+(us?"L":"K")+"7/(1-D"+j+"),0))-"+b+(us?"N":"M")+"7)";
          const threshold=us?"("+need+"-0.5)*"+b+"I7/"+b+"J7":need;
          put(v,j,"MAX(1,ROUNDUP("+threshold+"/"+b+"D7,0))*"+b+"D7");
        }else{
          put(v,j,"ROUND("+b+"C7*B"+j+"/"+b+"D7,0)*"+b+"D7");
          put("L",j,'IF(AND(C'+j+'>='+b+'F7,OR('+b+'G7="",C'+j+'<='+b+'G7)),"범위 내","범위 밖")');
        }
        put(rate,j,v+j+"/"+b+"C7");
        put(own,j,"ROUND("+v+j+"*("+b+"J7/"+b+"I7),0)");
        for(const [x,y,z,base,refund,cost] of [[ar,ap,am,v,"M","K"],[or,op,om,own,"N","L"]]){
          put(x,j,base+j+"+"+b+refund+"7");put(y,j,x+j+"-"+b+cost+"7");
          put(z,j,'IF('+x+j+'>0,'+y+j+'/'+x+j+',"")');
        }
        r(rate+j).setNumberFormat("0.0000%");
      }
      if(t.name==="지분 손익"){
        const row=t.rows[j-7],lot=row[21],last=row[23]==="예";
        let start=j;
        while(start>7&&t.rows[start-8][21]===lot)start--;
        for(const [col,src] of [["E","C"],["F","H"]]){
          const base="'공구 손익'!"+src+lot;
          put(col,j,last?base+(start===j?"":"-SUM("+col+start+":"+col+(j-1)+")"):"ROUND("+base+"*D"+j+",0)");
        }
        for(const [col,expr] of Object.entries({N:"ROUND(F@*H@*G@,0)",O:"ROUND(N@*I@,0)",P:"ROUND((F@+N@)*J@,0)",
          Q:"ROUND(P@*K@*L@/12,0)",R:"ROUND(P@*M@,0)",S:"E@+O@",T:"F@+N@+Q@+R@",U:"S@-T@",V:'IF(S@=0,"",U@/S@)'}))put(col,j,expr.replaceAll("@",String(j)));
      }
      if(t.name==="구성사 손익"){
        for(const [col,src] of Object.entries({C:"E",D:"F",E:"N",F:"O",G:"Q",H:"R",I:"S",J:"T",K:"U"})){
          put(col,j,"SUMIFS("+span("지분 손익",src)+","+span("지분 손익","X")+",$M"+j+")");
        }
        put("L",j,'IF(I'+j+'=0,"",K'+j+'/I'+j+')');
      }
      if(t.name==="공사비 내역"){
        const key=t.rows[j-7][1],isQty=key==="공구 물량";
        put("F",j,"ROUND(SUMIFS("+span(key,isQty?"E":"D")+","+span(key,isQty?"J":"F")+",$K"+j+"),6)");
        put("I",j,"ROUND(F"+j+"*G"+j+",0)");put("J",j,"ROUND(F"+j+"*H"+j+",0)");
      }
      if(t.name==="공구 손익"){
        for(const [to,from] of [["C","I"],["D","J"]])put(to,j,"SUMIFS("+span("공사비 내역",from)+","+span("공사비 내역","L")+",$K"+j+")");
        put("F",j,"ROUND(D"+j+"*E"+j+",0)");
      }
      if(t.name==="수주 손익")for(const h of ["C","D","F","G"])put(h,j,"SUM("+span("공구 손익",h)+")");
      if(["수주 손익","공구 손익"].includes(t.name)){
        put("H",j,"D"+j+"+F"+j+"+G"+j);put("I",j,"C"+j+"-H"+j);
        put("J",j,'IF(C'+j+'=0,"",I'+j+'/C'+j+')');
      }
      if(t.name==="원가 민감도"){
        put("C",j,"'수주 손익'!$C$7");put("D",j,"ROUND('수주 손익'!$H$7*(1+B"+j+"),0)");
        put("E",j,"C"+j+"-D"+j);put("F",j,'IF(C'+j+'=0,"",E'+j+'/C'+j+')');
      }
      if(t.name==="분할 검산")put("I",j,"E"+j+"-F"+j+"-G"+j+"-H"+j);
    }
    if(t.name==="공구 물량"){
      const lastItem=6+tables.find(v=>v.name==="물량 근거").rows.length;
      const range=col=>"'물량 근거'!$"+col+"$7:$"+col+"$"+lastItem;
      for(let j=7;j<=end;j++){
        const key=range("L")+",$J"+j;
        r("E"+j).formulas=[["=SUMIFS("+range("E")+","+key+")"]];
        r("F"+j).formulas=[["=COUNTIFS("+key+")"]];
        for(const [col,src] of [["G","모형"],["H","블록"],["I","외부참조"]]){
          r(col+j).formulas=[['=COUNTIFS('+key+','+range("G")+',"'+src+'")']];
        }
      }
      r("E7:E"+end).format.fill="#D7F1EB";
      r("E7:E"+end).format.font={name:font,size:10,bold:true,color:teal};
    }
    if(t.name==="측점")for(const col of ["F","G","O"])r(col+"7:"+col+end).format.horizontalAlignment="center";
    if(t.name==="순면적 증감"){
      t.rows.forEach((row,i)=>{
        const j=7+i;
        r("H"+j).formulas=[["=G"+j+"-F"+j]];
        if(row[9]!=null)r("K"+j).formulas=[["=J"+j+"-I"+j]];
      });
      r("K7:L"+end).format.fill="#D7F1EB";
      r("K7:L"+end).format.font={name:font,bold:true,size:10,color:teal};
    }
    if(t.name==="순면적"){
      t.rows.forEach((row,i)=>{
        const j=7+i;
        r("H"+j).formulas=[["=E"+j+"-F"+j]];
        if(row[9]!=null)r("I"+j).formulas=[["=H"+j+"*K"+j+"*K"+j]];
        if(row[10]!=null)r("J"+j).formulas=[["=I"+j+"/L"+j]];
      });
      r("H7:J"+end).format.fill="#D7F1EB";
      r("H7:J"+end).format.font={name:font,bold:true,size:10,color:teal};
    }
    if(["레이어","구조물"].includes(t.name)){
      const match=t.name==="레이어"?"B":"H";
      const keys="'객체'!$"+match+"$7:$"+match+"$"+n;
      for(let i=7;i<=end;i++){
        const k="$B"+i;
        r("C"+i).formulas=[["=COUNTIFS("+keys+","+k+")"]];
        for(const [to,from,cnt] of [["D","E","F"],["E","F","G"]]){
          const vals="'객체'!$"+from+"$7:$"+from+"$"+n;
          r(cnt+i).formulas=[['=COUNTIFS('+keys+','+k+','+vals+',">=0",'+vals+',"<>" )']];
          r(to+i).formulas=[['=IF('+cnt+i+'=0,"",SUMIFS('+vals+','+keys+','+k+'))']];
        }
        r("H"+i).formulas=[['=COUNTIFS('+keys+','+k+',\'객체\'!$E$7:$E$'+n+',"",\'객체\'!$F$7:$F$'+n+',"")']];
      }
    }
    if(t.name==="증감"){
      t.rows.forEach((row,i)=>{for(const [j,b,a] of [[3,"C","D"],[6,"F","G"],[9,"I","J"]]){
        if(row[j]!=null)r(col(j)+(i+7)).formulas=[["="+a+(i+7)+"-"+b+(i+7)]];
      }});
    }
  }
  const hdr=r("B6:"+last+"6");
  hdr.format.fill=navy;
  hdr.format.font={name:font,size:10,bold:true,color:"#FFFFFF"};
  hdr.format.horizontalAlignment="center";
  hdr.format.rowHeight=26;
  ranges.push([t.name,"A1:"+last+Math.min(end,24)]);
}
wb.recalculate();
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save("HJ.xlsx");
const saved=await SpreadsheetFile.importXlsx(await FileBlob.load("HJ.xlsx"));
for(const t of tables){
  const sheet=saved.worksheets.getItem(t.name);
  if(!sheet||sheet.getRange("B6").values[0][0]!==t.header[0])throw Error("sheet");
  if((t.note||["레이어","구조물","증감"].includes(t.name))&&t.rows.length){
    const rows=sheet.getRange("B7:"+col(t.header.length-1)+(6+t.rows.length)).values;
    for(let i=0;i<t.rows.length;i++)for(let j=0;j<t.header.length;j++){
      const expected=t.rows[i][j],actual=rows[i][j];
      if(typeof expected==="number"&&(typeof actual!=="number"||Math.abs(actual-expected)>1e-7*Math.max(1,Math.abs(expected))))throw Error(JSON.stringify([t.name,i,j,actual,expected]));
    }
  }
}
if(process.argv[2]==="--qa"){
  console.log((await saved.inspect({kind:"table",range:"레이어!B6:I16",include:"values,formulas",tableMaxRows:12,tableMaxCols:8})).ndjson);
  console.log((await saved.inspect({kind:"match",searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",options:{useRegex:true,maxResults:20}})).ndjson);
  for(const [sheetName,range] of ranges){
    const view=await saved.render({sheetName,range,scale:1,format:"png"});
    await fs.writeFile(sheetName+".png",new Uint8Array(await view.arrayBuffer()));
  }
  const original=saved.worksheets.getItem("객체").getRange("E7"),test=saved.worksheets.getItem("레이어").getRange("D7");
  if(original.values[0][0]===3000){
    for(const v of [3025,0,null]){original.values=[[v]];saved.recalculate();console.log("E7",v,"D7",test.values[0][0])}
  }
}
