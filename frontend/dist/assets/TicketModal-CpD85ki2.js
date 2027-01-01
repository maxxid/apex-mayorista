import{L as S,W as z,e as O,H as a,y as A,g as r,h as e,l as p,j as l,O as D,t as i,F as _,i as T,k as L,I as B,K as I,d as K,r as E,A as f}from"./index-D2a-wrh_.js";import{F as P,N as M}from"./marca-ESghhy-R.js";const R={class:"bg-white rounded-2xl shadow-2xl max-w-sm w-full max-h-[90vh] overflow-y-auto"},U={class:"flex items-center justify-between p-4 border-b border-slate-100"},V={class:"text-[10px] text-slate-400"},W={key:0},G={class:"flex items-center gap-2"},H={class:"text-center border-b-2 border-slate-900 pb-2 mb-2"},J={class:"font-bold text-sm uppercase"},X={class:"text-[9px] text-slate-500"},Y={class:"text-[9px] text-slate-400"},q={class:"font-bold text-sm mt-1"},Q={class:"space-y-0.5 mb-2"},Z={class:"w-full"},tt={key:0,class:"text-[9px] text-orange-600 font-bold"},et={class:"w-10 text-right"},ot={class:"w-20 text-right font-mono-data"},st={class:"w-20 text-right font-bold"},nt={class:"border-t border-slate-300 pt-1 space-y-0.5"},it={key:0,class:"flex justify-between text-[10px]"},at={class:"font-bold"},rt={class:"flex justify-between text-sm font-bold"},lt={class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[10px] space-y-0.5"},dt={class:"flex justify-between"},ct={class:"font-bold capitalize"},ut={key:0,class:"flex justify-between"},pt={class:"font-bold"},ft={key:0,class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[9px] space-y-0.5"},xt={class:"flex justify-between"},mt={class:"font-bold"},bt={key:1,class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[9px] space-y-0.5"},gt={class:"text-center text-[8px] text-slate-400 mt-3 pt-2 border-t border-slate-200"},kt=300,vt={__name:"TicketModal",props:{show:Boolean,ticket:{type:Object,default:()=>({items:[]})}},emits:["close","emitir-factura"],setup(n,{emit:C}){const x=n,m=C,b=E(null),g=E({}),N=f(()=>g.value.negocio_nombre||M),y=f(()=>{const t=s=>(Array.isArray(s)?s:[]).map(d=>String(d??"").trim()).filter(Boolean),o=g.value;return[...t(o.ticket_aliases).map(s=>`Alias: ${s}`),...t(o.ticket_titulares).map(s=>`Titular: ${s}`),...t(o.ticket_telefonos).map(s=>`Teléfono: ${s}`)]});async function j(){try{const t=await K.get("/api/autoventa/ticket-config");t&&(g.value=t)}catch(t){console.warn("No se pudo leer el nombre del negocio para el ticket",t)}}let w=0;function k(t){if(t.ctrlKey||t.metaKey||t.altKey)return;const o=t.key,s=document.activeElement,d=Date.now()-w<kt;if(o==="Escape"){t.preventDefault(),t.repeat||m("close");return}if(o==="Enter"){if(s&&s.tagName==="BUTTON"&&s!==b.value&&!d)return;t.preventDefault(),!d&&!t.repeat&&m("close");return}if(d||t.repeat||s&&["INPUT","TEXTAREA","SELECT"].includes(s.tagName))return;const h=String(o).toLowerCase();h==="p"?(t.preventDefault(),v()):h==="f"&&x.ticket.venta_id&&(t.preventDefault(),m("emitir-factura",x.ticket.venta_id))}S(()=>x.show,t=>{t?(j(),w=Date.now(),document.addEventListener("keydown",k),z(()=>{var o;return(o=b.value)==null?void 0:o.focus()})):document.removeEventListener("keydown",k)},{immediate:!0}),O(()=>document.removeEventListener("keydown",k));function $(t){return t.subtotal!=null?t.subtotal:t.por_kilo?t._importe!=null&&t._importe>0?t._importe:(t.precio_unitario||0)*(t.peso||0):(t._precio_neto||t.precio_unitario||0)*(t.cantidad||0)}const c=f(()=>{try{const t=JSON.parse(localStorage.getItem("apex_lookup_settings"));return(t==null?void 0:t.ticketWidth)||80}catch{return 80}}),F=f(()=>({width:"100%",maxWidth:c.value+"mm",margin:"0 auto",fontFamily:"'Courier New', monospace"}));function u(t){return t==null?"$0":"$"+Number(t).toLocaleString("es-AR",{minimumFractionDigits:2})}function v(){const t=document.getElementById("thermal-ticket");if(!t)return;const o=window.open("","_blank","width=300,height=600");o.document.write(`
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
  `),o.document.close(),setTimeout(()=>o.print(),300)}return(t,o)=>(a(),A(I,{to:"body"},[n.show?(a(),r("div",{key:0,class:"fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-sm",onClick:o[2]||(o[2]=B(s=>t.$emit("close"),["self"]))},[e("div",R,[e("div",U,[e("div",null,[o[4]||(o[4]=e("h3",{class:"font-bold text-slate-900 text-sm"},"Ticket de Venta",-1)),e("p",V,[o[3]||(o[3]=p("Enter/Esc cerrar · P imprimir",-1)),n.ticket.venta_id?(a(),r("span",W," · F factura")):l("",!0)])]),e("div",G,[n.ticket.venta_id?(a(),r("button",{key:0,onClick:o[0]||(o[0]=s=>t.$emit("emitir-factura",n.ticket.venta_id)),class:"px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1"},[...o[5]||(o[5]=[e("i",{class:"fa-solid fa-file-invoice"},null,-1),p(" FE ",-1)])])):l("",!0),e("button",{onClick:v,class:"px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1"},[...o[6]||(o[6]=[e("i",{class:"fa-solid fa-print"},null,-1),p(" Imprimir ",-1)])]),e("button",{ref_key:"closeBtn",ref:b,"aria-label":"Cerrar",onClick:o[1]||(o[1]=s=>t.$emit("close")),class:"w-7 h-7 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500/50 outline-none flex items-center justify-center transition"},[...o[7]||(o[7]=[e("i",{class:"fa-solid fa-xmark text-xs"},null,-1)])],512)])]),e("div",{id:"thermal-ticket",class:"p-4 font-mono text-[11px] leading-snug text-slate-900",style:D(F.value)},[e("div",H,[e("p",J,i(N.value),1),e("p",X,i(n.ticket.sucursal||"Sucursal Principal"),1),e("p",Y,i(n.ticket.fecha),1),e("p",q,"TICKET #"+i(n.ticket.numero),1)]),e("div",Q,[o[8]||(o[8]=e("div",{class:"flex justify-between text-[9px] font-bold text-slate-400 border-b border-dotted border-slate-300 pb-0.5"},[e("span",{class:"flex-1"},"Producto"),e("span",{class:"w-10 text-right"},"Cant"),e("span",{class:"w-20 text-right"},"Precio"),e("span",{class:"w-20 text-right"},"Subtotal")],-1)),(a(!0),r(_,null,T(n.ticket.items,(s,d)=>(a(),r("div",{key:d,class:"flex flex-wrap justify-end text-[10px]"},[e("span",Z,[p(i(s.nombre)+" ",1),s.oferta?(a(),r("span",tt,"["+i(s.oferta.tipo==="porcentaje"?s.oferta.valor+"% OFF":s.oferta.tipo==="monto_fijo"?"$"+s.oferta.valor+" OFF":"2x1")+"]",1)):l("",!0)]),e("span",et,i(s.por_kilo?(s.peso||0)+" kg":s.cantidad),1),e("span",ot,i(u(s.por_kilo?s.precio_unitario:s._precio_neto||s.precio_unitario)),1),e("span",st,i(u($(s))),1)]))),128))]),e("div",nt,[n.ticket.descuento?(a(),r("div",it,[o[9]||(o[9]=e("span",null,"Descuento",-1)),e("span",at,"- "+i(u(n.ticket.descuento)),1)])):l("",!0),e("div",rt,[o[10]||(o[10]=e("span",null,"TOTAL",-1)),e("span",null,i(u(n.ticket.total)),1)])]),e("div",lt,[e("div",dt,[o[11]||(o[11]=e("span",null,"Medio de pago",-1)),e("span",ct,i(n.ticket.medio_pago),1)]),n.ticket.cliente?(a(),r("div",ut,[o[12]||(o[12]=e("span",null,"Cliente",-1)),e("span",pt,i(n.ticket.cliente),1)])):l("",!0)]),n.ticket.factura?(a(),r("div",ft,[e("div",xt,[o[13]||(o[13]=e("span",null,"Factura Electrónica",-1)),e("span",mt,i(n.ticket.factura),1)])])):l("",!0),y.value.length?(a(),r("div",bt,[(a(!0),r(_,null,T(y.value,s=>(a(),r("p",{key:s,class:"font-semibold"},i(s),1))),128))])):l("",!0),e("div",gt,[o[14]||(o[14]=e("p",null,"Gracias por su compra",-1)),e("p",null,i(n.ticket.fecha),1),e("p",null,i(L(P)),1)])],4)])])):l("",!0)]))}};export{vt as _};
