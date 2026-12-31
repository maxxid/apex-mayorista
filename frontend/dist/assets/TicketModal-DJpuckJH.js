import{L as N,V as j,e as F,H as a,y as S,g as r,h as e,l as p,j as l,O as z,t as i,F as O,i as $,k as D,I as L,K as I,d as B,r as v,A as h}from"./index-BJAkMNmA.js";import{F as A,N as K}from"./marca-ESghhy-R.js";const P={class:"bg-white rounded-2xl shadow-2xl max-w-sm w-full max-h-[90vh] overflow-y-auto"},M={class:"flex items-center justify-between p-4 border-b border-slate-100"},R={class:"text-[10px] text-slate-400"},V={key:0},U={class:"flex items-center gap-2"},G={class:"text-center border-b-2 border-slate-900 pb-2 mb-2"},W={class:"font-bold text-sm uppercase"},H={class:"text-[9px] text-slate-500"},J={class:"text-[9px] text-slate-400"},X={class:"font-bold text-sm mt-1"},Y={class:"space-y-0.5 mb-2"},q={class:"w-full"},Q={key:0,class:"text-[9px] text-orange-600 font-bold"},Z={class:"w-10 text-right"},tt={class:"w-20 text-right font-mono-data"},et={class:"w-20 text-right font-bold"},ot={class:"border-t border-slate-300 pt-1 space-y-0.5"},nt={key:0,class:"flex justify-between text-[10px]"},st={class:"font-bold"},it={class:"flex justify-between text-sm font-bold"},at={class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[10px] space-y-0.5"},rt={class:"flex justify-between"},lt={class:"font-bold capitalize"},dt={key:0,class:"flex justify-between"},ct={class:"font-bold"},ut={key:0,class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[9px] space-y-0.5"},pt={class:"flex justify-between"},ft={class:"font-bold"},xt={class:"text-center text-[8px] text-slate-400 mt-3 pt-2 border-t border-slate-200"},mt=300,wt={__name:"TicketModal",props:{show:Boolean,ticket:{type:Object,default:()=>({items:[]})}},emits:["close","emitir-factura"],setup(s,{emit:_}){const f=s,x=_,m=v(null),g=v(K);async function T(){try{const t=await B.get("/api/autoventa/ticket-config");t!=null&&t.negocio_nombre&&(g.value=t.negocio_nombre)}catch(t){console.warn("No se pudo leer el nombre del negocio para el ticket",t)}}let w=0;function b(t){if(t.ctrlKey||t.metaKey||t.altKey)return;const o=t.key,n=document.activeElement,d=Date.now()-w<mt;if(o==="Escape"){t.preventDefault(),t.repeat||x("close");return}if(o==="Enter"){if(n&&n.tagName==="BUTTON"&&n!==m.value&&!d)return;t.preventDefault(),!d&&!t.repeat&&x("close");return}if(d||t.repeat||n&&["INPUT","TEXTAREA","SELECT"].includes(n.tagName))return;const y=String(o).toLowerCase();y==="p"?(t.preventDefault(),k()):y==="f"&&f.ticket.venta_id&&(t.preventDefault(),x("emitir-factura",f.ticket.venta_id))}N(()=>f.show,t=>{t?(T(),w=Date.now(),document.addEventListener("keydown",b),j(()=>{var o;return(o=m.value)==null?void 0:o.focus()})):document.removeEventListener("keydown",b)},{immediate:!0}),F(()=>document.removeEventListener("keydown",b));function E(t){return t.subtotal!=null?t.subtotal:t.por_kilo?t._importe!=null&&t._importe>0?t._importe:(t.precio_unitario||0)*(t.peso||0):(t._precio_neto||t.precio_unitario||0)*(t.cantidad||0)}const c=h(()=>{try{const t=JSON.parse(localStorage.getItem("apex_lookup_settings"));return(t==null?void 0:t.ticketWidth)||80}catch{return 80}}),C=h(()=>({width:"100%",maxWidth:c.value+"mm",margin:"0 auto",fontFamily:"'Courier New', monospace"}));function u(t){return t==null?"$0":"$"+Number(t).toLocaleString("es-AR",{minimumFractionDigits:2})}function k(){const t=document.getElementById("thermal-ticket");if(!t)return;const o=window.open("","_blank","width=300,height=600");o.document.write(`
    <!DOCTYPE html><html><head><meta charset="UTF-8"><title>Ticket</title>
    <style>
      * { margin:0; padding:0; box-sizing:border-box; }
      body {
        font-family:'Courier New',monospace;
        font-size:11px;
        width:${c.value}mm;
        margin:0 auto;
        padding:4mm;
        color:#000;
        background:#fff;
      }
      .text-center { text-align:center; }
      .border-b-2 { border-bottom:2px solid #000; }
      .border-b { border-bottom:1px dashed #999; }
      .border-dotted { border-bottom:1px dotted #999; }
      .border-t { border-top:1px solid #999; }
      .border-t-2 { border-top:2px solid #000; }
      .pb-2 { padding-bottom:2px; }
      .mb-2 { margin-bottom:2px; }
      .mt-1 { margin-top:1px; }
      .mt-2 { margin-top:2px; }
      .mt-3 { margin-top:3px; }
      .pt-1 { padding-top:1px; }
      .pt-2 { padding-top:2px; }
      .space-y-0\\.5 > * + * { margin-top:0.5px; }
      .flex { display:flex; }
      .flex-wrap { flex-wrap:wrap; }
      .justify-end { justify-content:flex-end; }
      .w-full { width:100%; }
      .uppercase { text-transform:uppercase; }
      .capitalize { text-transform:capitalize; }
      .flex-col { flex-direction:column; }
      .items-center { align-items:center; }
      .justify-between { justify-content:space-between; }
      .font-bold { font-weight:bold; }
      .text-\\[9px\\] { font-size:9px; }
      .text-\\[10px\\] { font-size:10px; }
      .text-\\[11px\\] { font-size:11px; }
      .text-\\[8px\\] { font-size:8px; }
      .text-sm { font-size:11px; }
      .text-orange-600 { color:#ea580c; }
      .text-slate-400 { color:#94a3b8; }
      .text-slate-500 { color:#64748b; }
      .text-slate-900 { color:#0f172a; }
      .w-10 { width:10mm; }
      .w-20 { width:20mm; }
      .flex-1 { flex:1; }
      .truncate { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .text-right { text-align:right; }
      .font-mono { font-family:'Courier New',monospace; }
      .font-mono-data { font-family:'Courier New',monospace; }
      .pb-0\\.5 { padding-bottom:0.5px; }
      @page { size:${c.value}mm auto; margin:0; }
      @media print {
        body { width:${c.value}mm; }
        button { display:none; }
      }
    </style></head><body>${t.innerHTML}</body></html>
  `),o.document.close(),setTimeout(()=>o.print(),300)}return(t,o)=>(a(),S(I,{to:"body"},[s.show?(a(),r("div",{key:0,class:"fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-sm",onClick:o[2]||(o[2]=L(n=>t.$emit("close"),["self"]))},[e("div",P,[e("div",M,[e("div",null,[o[4]||(o[4]=e("h3",{class:"font-bold text-slate-900 text-sm"},"Ticket de Venta",-1)),e("p",R,[o[3]||(o[3]=p("Enter/Esc cerrar · P imprimir",-1)),s.ticket.venta_id?(a(),r("span",V," · F factura")):l("",!0)])]),e("div",U,[s.ticket.venta_id?(a(),r("button",{key:0,onClick:o[0]||(o[0]=n=>t.$emit("emitir-factura",s.ticket.venta_id)),class:"px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1"},[...o[5]||(o[5]=[e("i",{class:"fa-solid fa-file-invoice"},null,-1),p(" FE ",-1)])])):l("",!0),e("button",{onClick:k,class:"px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1"},[...o[6]||(o[6]=[e("i",{class:"fa-solid fa-print"},null,-1),p(" Imprimir ",-1)])]),e("button",{ref_key:"closeBtn",ref:m,"aria-label":"Cerrar",onClick:o[1]||(o[1]=n=>t.$emit("close")),class:"w-7 h-7 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500/50 outline-none flex items-center justify-center transition"},[...o[7]||(o[7]=[e("i",{class:"fa-solid fa-xmark text-xs"},null,-1)])],512)])]),e("div",{id:"thermal-ticket",class:"p-4 font-mono text-[11px] leading-snug text-slate-900",style:z(C.value)},[e("div",G,[e("p",W,i(g.value),1),e("p",H,i(s.ticket.sucursal||"Sucursal Principal"),1),e("p",J,i(s.ticket.fecha),1),e("p",X,"TICKET #"+i(s.ticket.numero),1)]),e("div",Y,[o[8]||(o[8]=e("div",{class:"flex justify-between text-[9px] font-bold text-slate-400 border-b border-dotted border-slate-300 pb-0.5"},[e("span",{class:"flex-1"},"Producto"),e("span",{class:"w-10 text-right"},"Cant"),e("span",{class:"w-20 text-right"},"Precio"),e("span",{class:"w-20 text-right"},"Subtotal")],-1)),(a(!0),r(O,null,$(s.ticket.items,(n,d)=>(a(),r("div",{key:d,class:"flex flex-wrap justify-end text-[10px]"},[e("span",q,[p(i(n.nombre)+" ",1),n.oferta?(a(),r("span",Q,"["+i(n.oferta.tipo==="porcentaje"?n.oferta.valor+"% OFF":n.oferta.tipo==="monto_fijo"?"$"+n.oferta.valor+" OFF":"2x1")+"]",1)):l("",!0)]),e("span",Z,i(n.por_kilo?(n.peso||0)+" kg":n.cantidad),1),e("span",tt,i(u(n.por_kilo?n.precio_unitario:n._precio_neto||n.precio_unitario)),1),e("span",et,i(u(E(n))),1)]))),128))]),e("div",ot,[s.ticket.descuento?(a(),r("div",nt,[o[9]||(o[9]=e("span",null,"Descuento",-1)),e("span",st,"- "+i(u(s.ticket.descuento)),1)])):l("",!0),e("div",it,[o[10]||(o[10]=e("span",null,"TOTAL",-1)),e("span",null,i(u(s.ticket.total)),1)])]),e("div",at,[e("div",rt,[o[11]||(o[11]=e("span",null,"Medio de pago",-1)),e("span",lt,i(s.ticket.medio_pago),1)]),s.ticket.cliente?(a(),r("div",dt,[o[12]||(o[12]=e("span",null,"Cliente",-1)),e("span",ct,i(s.ticket.cliente),1)])):l("",!0)]),s.ticket.factura?(a(),r("div",ut,[e("div",pt,[o[13]||(o[13]=e("span",null,"Factura Electrónica",-1)),e("span",ft,i(s.ticket.factura),1)])])):l("",!0),e("div",xt,[o[14]||(o[14]=e("p",null,"Gracias por su compra",-1)),e("p",null,i(s.ticket.fecha),1),e("p",null,i(D(A)),1)])],4)])])):l("",!0)]))}};export{wt as _};
