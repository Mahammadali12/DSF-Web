// Physical codes keep the game bindings independent of the text layout.
const map={
    Escape:[1,27],Backspace:[14,8],Tab:[15,9],Enter:[28,13],ControlLeft:[29,17],ControlRight:[157,17],
    ShiftLeft:[42,16],ShiftRight:[54,16],AltLeft:[56,18],AltRight:[184,18],Space:[57,32],
    ArrowUp:[200,38],ArrowDown:[208,40],ArrowLeft:[203,37],ArrowRight:[205,39],
    Home:[199,36],End:[207,35],PageUp:[201,33],PageDown:[209,34],Delete:[211,46],
    Minus:[12,189],Equal:[13,187],Comma:[51,188],Period:[52,190],Slash:[53,191],
    NumpadEnter:[156,13],Numpad0:[82,96]
};
for(const [row,start] of [['QWERTYUIOP',16],['ASDFGHJKL',30],['ZXCVBNM',44]]){
    [...row].forEach((k,i)=>map['Key'+k]=[start+i,k.charCodeAt(0)]);
}
for(let i=0;i<10;i++)map['Digit'+i]=[i?i+1:11,48+i];
for(let i=1;i<=12;i++)map['F'+i]=[i<=10?58+i:76+i,111+i];
export function controls(worker){
    const send=data=>worker.postMessage(data);
    function key(event){
        const code=map[event.code];
        if(!code||event.metaKey||event.repeat)return;
        if(event.target instanceof HTMLButtonElement && ['Space','Enter'].includes(event.code))return;
        if(!event.ctrlKey&&['Space','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.code))
            event.preventDefault();
        send({kind:'key',scan:code[0],vk:code[1],down:event.type==='keydown'});
    }
    addEventListener('keydown',key);
    addEventListener('keyup',key);
    let last='';
    function reset(){send({kind:'reset'});last=''}
    addEventListener('blur',reset);
    document.addEventListener('visibilitychange',()=>{if(document.hidden)reset()});
    addEventListener('mousemove',e=>send({kind:'move',dx:e.movementX,dy:e.movementY}));
    addEventListener('wheel',e=>send({kind:'move',wheel:-Math.sign(e.deltaY)*120}),{passive:true});
    for(const event of ['mousedown','mouseup'])addEventListener(event,e=>{
        const index=[0,2,1,3,4][e.button];
        if(index!==undefined)send({kind:'button',index,down:event==='mousedown'});
    });
    const mask=[4096,8192,16384,32768,256,512,0,0,32,16,64,128,1,2,4,8];
    function poll(){
        requestAnimationFrame(poll);
        if(document.hidden||!document.hasFocus())return;
        const pad=Array.from(navigator.getGamepads?.()??[]).find(p=>p?.connected&&p.mapping==='standard');
        const state=pad?[mask.reduce((v,m,i)=>v|(pad.buttons[i]?.pressed?m:0),0),
            ...[6,7].map(i=>Math.round(255*(pad.buttons[i]?.value||0))),
            ...[0,1,2,3].map(i=>Math.round((i%2?-32767:32767)*(pad.axes[i]||0)))]:null;
        const next=state?.join(',')||'';
        if(next!==last){last=next;send({kind:'pad',state})}
    }
    requestAnimationFrame(poll);
}
