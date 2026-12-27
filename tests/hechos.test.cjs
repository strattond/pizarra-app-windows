const {test}=require("node:test");
const assert=require("node:assert/strict");
const H=require("../web/assets/hechos.js");
const titulo=t=>t;
const m=(type,t,score=1,kind="fallo",id=type+t)=>({type,t,score,kind,id});

test("Un equipo con más jugadores de los que puede tener se nota; el árbitro y lo estimado no cuentan",()=>{
  const pista=(team,extra={})=>({team,role:"player",f0:0,x:[1,1,1,1],...extra});
  const d=n=>({meta:{frames:4,profile:{players:11}},tracks:Array.from({length:n},()=>pista("A"))});
  assert.equal(H.sobran(d(11)),0);
  assert.equal(H.sobran(d(12)),1);
  const con=d(11);con.tracks.push(pista("A",{role:"referee"}),pista("A",{est:[[0,3]]}));
  assert.equal(H.sobran(con),0);
  const siete={meta:{frames:4,profile:{players:7}},tracks:Array.from({length:8},()=>pista("B"))};
  assert.equal(H.sobran(siete),1);
});
test("Las jugadas clave no repiten siempre el mismo aviso y respetan lo validado",()=>{
  const ms=[m("linea",1,9),m("linea",2,8),m("linea",3,7),m("linea",4,1),m("bloque",5,2),m("presion",6,1,"acierto")];
  assert.deepEqual(H.variados(ms,5,2).map(x=>x.t),[1,2,5,6]);
  assert.deepEqual(H.variados(ms,3,2,x=>x.t===4).map(x=>x.t),[1,2,4].filter(t=>t!==2).concat(5).sort());
});
test("Cada hecho sale solo con base, y sin datos no se inventa nada",()=>{
  assert.deepEqual(H.lista({k:"A",moments:[],titulo}),[]);
  const style={A:{box_entries:5,final_third_entries:20,field_tilt_pct:37.3},B:{box_entries:19,final_third_entries:25,field_tilt_pct:62.7}};
  const base={k:"A",estilo:true,team_style:style,phases:[{type:"llegada_area",team:"A",t:7},{type:"llegada_area",team:"B",t:9}],titulo};
  const ids=x=>H.lista(x).map(h=>h.id);
  assert.deepEqual(ids({...base,moments:[]}),["llegadas","territorio"]);
  assert.deepEqual(H.lista({...base,moments:[]})[0].ts,[7]);
  assert.deepEqual(ids({...base,estilo:false,moments:[]}),[]);
  const reac=[1,2,3].map(t=>m("sin_presion",t)).concat([4,5].map(t=>m("presion_inmediata",t,1,"acierto")));
  assert.deepEqual(ids({k:"A",moments:reac,titulo}),["reaccion"]);
  assert.deepEqual(ids({k:"A",moments:reac.slice(1),titulo}),[]);
  assert.match(H.lista({k:"A",moments:[1,2,3].map(t=>m("linea",t)),titulo})[0].txt,/«linea»: 3 veces/);
});
test("El cambio de ritmo solo se dice si es claro",()=>{
  const r=(a,b)=>H.lista({k:"A",moments:[],titulo,ritmo:[{v:a,min0:0,min1:15},{v:null,min0:15,min1:30},{v:b,min0:75,min1:90}]});
  assert.equal(r(100,95).length,0);
  assert.match(r(100,80)[0].txt,/20 % menos por minuto en el último tramo medido \(75–90'\)/);
});
