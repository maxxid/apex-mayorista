import{L as E,a3 as _,e as C,H as r,y as j,g as a,h as t,l as p,j as l,O as N,t as i,F as S,i as $,I as F,K as z,r as L,A as w}from"./index-DX0E9sOV.js";const D={class:"bg-white rounded-2xl shadow-2xl max-w-sm w-full max-h-[90vh] overflow-y-auto"},B={class:"flex items-center justify-between p-4 border-b border-slate-100"},O={class:"text-[10px] text-slate-400"},A={key:0},I={class:"flex items-center gap-2"},P={class:"text-center border-b-2 border-slate-900 pb-2 mb-2"},K={class:"text-[9px] text-slate-500"},M={class:"text-[9px] text-slate-400"},R={class:"font-bold text-sm mt-1"},U={class:"space-y-0.5 mb-2"},V={class:"flex-1 truncate"},W={key:0,class:"text-[9px] text-orange-600 font-bold"},G={class:"w-10 text-right"},H={class:"w-20 text-right font-mono-data"},J={class:"w-20 text-right font-bold"},X={class:"border-t border-slate-300 pt-1 space-y-0.5"},Y={key:0,class:"flex justify-between text-[10px]"},q={class:"font-bold"},Q={class:"flex justify-between text-sm font-bold"},Z={class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[10px] space-y-0.5"},tt={class:"flex justify-between"},et={class:"font-bold capitalize"},ot={key:0,class:"flex justify-between"},nt={class:"font-bold"},st={key:0,class:"border-t border-dotted border-slate-300 mt-2 pt-1 text-[9px] space-y-0.5"},it={class:"flex justify-between"},rt={class:"font-bold"},at={class:"text-center text-[8px] text-slate-400 mt-3 pt-2 border-t border-slate-200"},lt=300,ct={__name:"TicketModal",props:{show:Boolean,ticket:{type:Object,default:()=>({items:[]})}},emits:["close","emitir-factura"],setup(s,{emit:v}){const f=s,x=v,m=L(null);let g=0;function b(o){if(o.ctrlKey||o.metaKey||o.altKey)return;const e=o.key,n=document.activeElement,d=Date.now()-g<lt;if(e==="Escape"){o.preventDefault(),o.repeat||x("close");return}if(e==="Enter"){if(n&&n.tagName==="BUTTON"&&n!==m.value&&!d)return;o.preventDefault(),!d&&!o.repeat&&x("close");return}if(d||o.repeat||n&&["INPUT","TEXTAREA","SELECT"].includes(n.tagName))return;const y=String(e).toLowerCase();y==="p"?(o.preventDefault(),k()):y==="f"&&f.ticket.venta_id&&(o.preventDefault(),x("emitir-factura",f.ticket.venta_id))}E(()=>f.show,o=>{o?(g=Date.now(),document.addEventListener("keydown",b),_(()=>{var e;return(e=m.value)==null?void 0:e.focus()})):document.removeEventListener("keydown",b)},{immediate:!0}),C(()=>document.removeEventListener("keydown",b));function h(o){return o.subtotal!=null?o.subtotal:o.por_kilo?o._importe!=null&&o._importe>0?o._importe:(o.precio_unitario||0)*(o.peso||0):(o._precio_neto||o.precio_unitario||0)*(o.cantidad||0)}const c=w(()=>{try{const o=JSON.parse(localStorage.getItem("apex_lookup_settings"));return(o==null?void 0:o.ticketWidth)||80}catch{return 80}}),T=w(()=>({width:"100%",maxWidth:c.value+"mm",margin:"0 auto",fontFamily:"'Courier New', monospace"}));function u(o){return o==null?"$0":"$"+Number(o).toLocaleString("es-AR",{minimumFractionDigits:2})}function k(){const o=document.getElementById("thermal-ticket");if(!o)return;const e=window.open("","_blank","width=300,height=600");e.document.write(`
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
    </style></head><body>${o.innerHTML}</body></html>
  `),e.document.close(),setTimeout(()=>e.print(),300)}return(o,e)=>(r(),j(z,{to:"body"},[s.show?(r(),a("div",{key:0,class:"fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-sm",onClick:e[2]||(e[2]=F(n=>o.$emit("close"),["self"]))},[t("div",D,[t("div",B,[t("div",null,[e[4]||(e[4]=t("h3",{class:"font-bold text-slate-900 text-sm"},"Ticket de Venta",-1)),t("p",O,[e[3]||(e[3]=p("Enter/Esc cerrar · P imprimir",-1)),s.ticket.venta_id?(r(),a("span",A," · F factura")):l("",!0)])]),t("div",I,[s.ticket.venta_id?(r(),a("button",{key:0,onClick:e[0]||(e[0]=n=>o.$emit("emitir-factura",s.ticket.venta_id)),class:"px-3 py-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1"},[...e[5]||(e[5]=[t("i",{class:"fa-solid fa-file-invoice"},null,-1),p(" FE ",-1)])])):l("",!0),t("button",{onClick:k,class:"px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-bold transition flex items-center gap-1"},[...e[6]||(e[6]=[t("i",{class:"fa-solid fa-print"},null,-1),p(" Imprimir ",-1)])]),t("button",{ref_key:"closeBtn",ref:m,"aria-label":"Cerrar",onClick:e[1]||(e[1]=n=>o.$emit("close")),class:"w-7 h-7 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500/50 outline-none flex items-center justify-center transition"},[...e[7]||(e[7]=[t("i",{class:"fa-solid fa-xmark text-xs"},null,-1)])],512)])]),t("div",{id:"thermal-ticket",class:"p-4 font-mono text-[11px] leading-snug text-slate-900",style:N(T.value)},[t("div",P,[e[8]||(e[8]=t("p",{class:"font-bold text-sm"},"ApexERP",-1)),t("p",K,i(s.ticket.sucursal||"Sucursal Principal"),1),t("p",M,i(s.ticket.fecha),1),t("p",R,"TICKET #"+i(s.ticket.numero),1)]),t("div",U,[e[9]||(e[9]=t("div",{class:"flex justify-between text-[9px] font-bold text-slate-400 border-b border-dotted border-slate-300 pb-0.5"},[t("span",{class:"flex-1"},"Producto"),t("span",{class:"w-10 text-right"},"Cant"),t("span",{class:"w-20 text-right"},"Precio"),t("span",{class:"w-20 text-right"},"Subtotal")],-1)),(r(!0),a(S,null,$(s.ticket.items,(n,d)=>(r(),a("div",{key:d,class:"flex justify-between text-[10px]"},[t("span",V,[p(i(n.nombre)+" ",1),n.oferta?(r(),a("span",W,"["+i(n.oferta.tipo==="porcentaje"?n.oferta.valor+"% OFF":n.oferta.tipo==="monto_fijo"?"$"+n.oferta.valor+" OFF":"2x1")+"]",1)):l("",!0)]),t("span",G,i(n.por_kilo?(n.peso||0)+" kg":n.cantidad),1),t("span",H,i(u(n.por_kilo?n.precio_unitario:n._precio_neto||n.precio_unitario)),1),t("span",J,i(u(h(n))),1)]))),128))]),t("div",X,[s.ticket.descuento?(r(),a("div",Y,[e[10]||(e[10]=t("span",null,"Descuento",-1)),t("span",q,"- "+i(u(s.ticket.descuento)),1)])):l("",!0),t("div",Q,[e[11]||(e[11]=t("span",null,"TOTAL",-1)),t("span",null,i(u(s.ticket.total)),1)])]),t("div",Z,[t("div",tt,[e[12]||(e[12]=t("span",null,"Medio de pago",-1)),t("span",et,i(s.ticket.medio_pago),1)]),s.ticket.cliente?(r(),a("div",ot,[e[13]||(e[13]=t("span",null,"Cliente",-1)),t("span",nt,i(s.ticket.cliente),1)])):l("",!0)]),s.ticket.factura?(r(),a("div",st,[t("div",it,[e[14]||(e[14]=t("span",null,"Factura Electrónica",-1)),t("span",rt,i(s.ticket.factura),1)])])):l("",!0),t("div",at,[e[15]||(e[15]=t("p",null,"Gracias por su compra",-1)),t("p",null,i(s.ticket.fecha),1)])],4)])])):l("",!0)]))}};export{ct as _};
