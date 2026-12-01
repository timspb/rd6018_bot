/* Shared read-only goal catalog served by Python service_program_preview.
   No local stage engine, second recipe schema or physical output calls. */
"use strict";
(async function(){
 const goal=document.getElementById("serviceGoal");
 const status=document.getElementById("serviceGoalStatus");
 const open=document.getElementById("serviceOpenNative");
 const chemistry=document.getElementById("chem");
 if(!goal||!status||!open||!chemistry)return;
 let catalog;
 try{
   const response=await fetch("/api/service-goals",{cache:"no-store"});
   if(!response.ok)throw Error("Service catalog unavailable");
   catalog=await response.json();
   if(!Array.isArray(catalog.goals)||!catalog.native_recipes||
      catalog.physical_start_authorized!==false)throw Error("Invalid service catalog");
 }catch(err){
   status.textContent=String(err.message);
   open.disabled=true;
   return;
 }
 for(const item of catalog.goals){
   const option=document.createElement("option");
   option.value=item.id;
   option.textContent=item.label;
   goal.appendChild(option);
 }
 const label=()=>({
   "Ca/Ca":"ca_ca","EFB":"efb","AGM":"agm",
 })[chemistry.value];
 function render(){
   const key=label(), intent=goal.value;
   const recipe=(catalog.native_recipes[key]||{})[intent];
   open.disabled=!recipe;
   status.textContent=recipe
     ? "Подходящий native-рецепт: "+recipe+". Сначала диагностика и проверка применимости; выбор не запускает RD6018."
     : intent==="capacity"
       ? "Контроль ёмкости: обязательны полный модельный заряд, REST и измеренная CC-сессия. BW600/XH: аппаратный HOLD."
       : "Первичная диагностика использует реальные измерения и историю в Telegram /battery_assess. Нет автоматического воздействия.";
 }
 goal.addEventListener("change",render);
 chemistry.addEventListener("change",render);
 open.addEventListener("click",()=>{
   const recipe=(catalog.native_recipes[label()]||{})[goal.value];
   if(!recipe)return;
   const preset=document.getElementById("nativePreset");
   const section=document.getElementById("nativeStudio");
   if(!preset || !Array.from(preset.options).some(option=>option.value===recipe)){
     status.textContent="Рецепт недоступен в текущем Native Studio.";return;
   }
   preset.value=recipe;
   preset.dispatchEvent(new Event("change",{bubbles:true}));
   if(section)section.scrollIntoView({behavior:"smooth",block:"start"});
 });
 render();
})();
