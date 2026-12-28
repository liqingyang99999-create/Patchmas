/* Patchmas • six releases, knitted locally. Geometry is in 1000 × 880 loom units.
   Each insert remains centred under its original accessible HTML button. */
const wine='#a10e24', red='#e52332', deep='#63182b', pine='#005543'
const fir='#17473d', gold='#ffc55d', cream='#fff0ca'
const hues={
  urgent:   ['#bd0928','#fff4d9','#ff9374'],
  watch:    ['#ffc652','#693014','#ffe39a'],
  quiet:    ['#fff0c9','#064e44','#ffedc1'],
  reviewed: ['#107759','#fffee2','#8bdbb2'],
  empty:    ['#aa2536','#ef9185','#d75557']
}
const motifs=['star','elk','gift','tree','heart','bell']
const charts={
  star:[
    '......x......',
    '..x..xxx..x..',
    '.xxx..x..xxx.',
    '..xxx.x.xxx..',
    '...xx.x.xx...',
    '.x...xxx...x.',
    'xxxxxx.xxxxxx',
    '.x...xxx...x.',
    '...xx.x.xx...',
    '..xxx.x.xxx..',
    '.xxx..x..xxx.',
    '..x..xxx..x..',
    '......x......'
  ],
  elk:[
    '.x.........x.',
    '.x.x.....x.x.',
    'xxxx.....xxxx',
    '..xxx...xxx..',
    '....x...x....',
    'xx.xxxxxxx.xx',
    '.xxxxxxxxxxx.',
    '...xxxxxxx...',
    '...x.xxx.x...',
    '...xxxxxxx...',
    '....xxxxx....',
    '....xooox....',
    '.....xxx.....'
  ],
  gift:[
    '...xx...xx...',
    '..xxxx.xxxx..',
    '..xx.xxx.xx..',
    '...xxxxxxx...',
    'xxxxxxxxxxxxx',
    'xxxxx...xxxxx',
    '.............',
    '.xxxx...xxxx.',
    '.xxxx...xxxx.',
    '.xxxx...xxxx.',
    '.xxxx...xxxx.',
    '.xxxx...xxxx.',
    '.xxxx...xxxx.'
  ],
  tree:[
    '......x......',
    '.....xxx.....',
    '....xxxxx....',
    '...xxxxxxx...',
    '.....xxx.....',
    '....xxxxx....',
    '...xxxxxxx...',
    '..xxxxxxxxx..',
    '....xxxxx....',
    '...xxxxxxx...',
    '..xxxxxxxxx..',
    '.xxxxxxxxxxx.',
    '.....xxx.....'
  ],
  heart:[
    '.............',
    '..xxx...xxx..',
    '.xxxxx.xxxxx.',
    'xxxxxxxxxxxxx',
    'xxxxxxxxxxxxx',
    'xxxxxxxxxxxxx',
    'xxxxxxxxxxxxx',
    '.xxxxxxxxxxx.',
    '..xxxxxxxxx..',
    '...xxxxxxx...',
    '....xxxxx....',
    '.....xxx.....',
    '......x......'
  ],
  bell:[
    '.....xxx.....',
    '.....x.x.....',
    '....xxxxx....',
    '...xxxxxxx...',
    '...xxxxxxx...',
    '...xxxxxxx...',
    '...xxxxxxx...',
    '...xxxxxxx...',
    '..xxxxxxxxx..',
    '.xxxxxxxxxxx.',
    '.xxxxxxxxxxx.',
    '.............',
    '.....xxx.....'
  ],
  check:[
    '.............',
    '.............',
    '...........x.',
    '..........xxx',
    '.........xxxx',
    '........xxxx.',
    '.xx....xxxx..',
    'xxxx..xxxx...',
    '.xxxxxxxx....',
    '..xxxxxx.....',
    '...xxxx......',
    '....xx.......',
    '.............'
  ]
}
const smallStar=['....x....','.xx.x.xx.','.x.xxx.x.','..xx.xx..','xxx...xxx','..xx.xx..','.x.xxx.x.','.xx.x.xx.','....x....']
const firTree=['....x....','...xxx...','..xxxxx..','...xxx...','..xxxxx..','.xxxxxxx.','..xxxxx..','.xxxxxxx.','xxxxxxxxx','....x....']
const mod=(x,n)=>((x%n)+n)%n
const center=i=>[340+i%3*160,378+Math.floor(i/3)*161]
function noise(x,y) {
  let n=(x+5)*11357+(y+7)*77567
  n=Math.imul(n ^ (n>>>13),8128373)
  return ((n ^ n>>>15)&65535)/65535
}
function surface(w,h=w) {
  const el=document.createElement('canvas')
  el.width=w; el.height=h
  return el
}
function paint(c,p,color) {
  c.fillStyle=color
  c.fill(typeof p==='string'?new Path2D(p):p)
}
function line(c,p,color,width) {
  c.strokeStyle=color; c.lineWidth=width
  c.stroke(typeof p==='string'?new Path2D(p):p)
}
function gradient(c,x,y,x1,y1,stops) {
  const g=c.createLinearGradient(x,y,x1,y1)
  for(const [pos,col] of stops) g.addColorStop(pos,col)
  return g
}
function circle(c,x,y,r,color) {
  c.beginPath(); c.arc(x,y,r,0,2*Math.PI)
  c.fillStyle=color; c.fill()
}
// Draw a small atlas once. Each strand has a shadow, two twisted plies and a
// narrow highlight. Its lower point tucks under the following row of stitches.
const yarns=new Map()
function yarn(color) {
  if(yarns.has(color)) return yarns.get(color)
  const tile=surface(20,23), c=tile.getContext('2d')
  c.fillStyle=color; c.fillRect(0,1,20,20)
  c.fillStyle='rgba(36,0,18,.23)'; c.fillRect(0,1,20,20)
  c.lineCap='round'
  const legs=['M2.9 1.6 Q4.4 13 10.5 18.4','M17.1 1.2 Q16.2 12 10.3 18']
  for(const [i,l] of legs.entries()){
    line(c,l,'#20041930',9)
    line(c,l,color,7.6)
    line(c,l,i?'#39162b20':'#ffffff08',6)
    line(c,i?'M16 2.1 Q14.5 11 9.5 16.5':'M1.8 2.1 Q3.1 11.5 8.6 17','#fffae136',2.2)
    line(c,i?'M18.6 1.8 Q17.4 12 11.6 18.7':'M4.9 1.8 Q6 11.6 12 17.5','#1f071d20',1.5)
  }
  for(let i=0;i<3;i++){
    const y=3.5+4.4*i, x=2.7+i*1.45
    line(c,'M'+(x-1.6)+' '+(y+2)+' l4 -3 M'+(21-x)+' '+(y+1.5)+' l-3 -2.8','#fff6cf22',.88)
  }
  yarns.set(color,tile)
  return tile
}
const stamp=(c,x,y,w,h,color)=>{
  c.drawImage(yarn(color),x-w*.518,y-h*.57,w*1.036,h*1.26)
}
function nordic(x,y) {
  if(y===0||y===12) return cream
  if(y===1||y===11) return pine
  const col=mod(x+4,12)
  if(smallStar[y-2]?.[col]==='x') return cream
  if((col===10&&Math.abs(y-6)===1)||(Math.abs(col-10)===1&&y===6)) return gold
  return pine
}
function colorAt(x,y) {
  if(y>=87) return mod(x,2)?wine:red
  if(y>=73) return nordic(x,y-73)
  if(y>=12&&y<=24) return nordic(x,y-12)
  if(y===10 || y===26 || y===71) return mod(x,3)===0?gold:wine
  if(y<30||y>=69) return mod(x+(y%4)*3,12)===0&&y%2===0?cream:red
  if(y===49||y===50) return (mod(x,4)<2)===(y===49)?gold:wine
  const edge=Math.abs(x)
  if(edge===10||edge===30) return y%4===0?gold:y%4===2?cream:wine
  return red
}
const torso='M239 119 Q254 103 385 79 Q500 111 615 79 Q746 103 761 119 L786 253 Q773 354 769 486 Q767 605 776 730 L769 799 Q704 825 500 822 Q296 825 231 799 L224 730 Q233 605 231 486 Q227 354 214 253Z'
const arm='M-36 10 Q-76 25 -84 87 Q-80 178 -79 262 L-70 452 Q-69 478 -60 531 Q0 549 65 531 L70 448 L91 93 Q84 18 37 2Z'
function sleeve(c,flip) {
  c.save()
  if(flip){ c.translate(1000,0); c.scale(-1,1) }
  c.translate(288,105); c.rotate(.402)
  paint(c,arm,wine); c.clip(new Path2D(arm))
  for(let y=-1;y<=72;y++){
    for(let x=-11;x<=12;x++){
      let color=red
      if(y>=61) color=mod(x,2)?wine:red
      else if(y>=11&&y<=23) color=nordic(x+5,y-11)
      else if(y>=47&&y<=59) color=nordic(x+5,y-47)
      else if(y===25||y===45) color=gold
      else if(y===26||y===44) color=fir
      else if(y>26&&y<44){
        const i=mod(x+9,10),v=y-30
        color=firTree[v]?.[i]==='x'?fir:cream
        if((v===-1||v===11)&&i===4) color=red
        if((v===-2||v===12)&&i===9) color=red
      }else if(mod(x+y,7)===0&&y%4===1) color=gold
      const t=noise(x,y)-.5
      stamp(c,x*8+t*.6,y*7.68+6*Math.cos(x/4)+t*.6,8.1,7.8,color)
    }
  }
  // Longitudinal tension, shoulder roll and the cast shadow under the chest.
  paint(c,arm,gradient(c,-82,0,79,0,[
    [0,'#3b0f2160'],[.07,'#f9b88725'],[.19,'#fff4bf12'],[.42,'#ffebc000'],
    [.61,'#42152b0a'],[.71,'#44102831'],[.82,'#4714281c'],[1,'#380d23b0']]))
  paint(c,arm,gradient(c,0,0,0,545,[
    [0,'#8f19351f'],[.1,'#fff4c311'],[.31,'#4010220b'],[.54,'#72213809'],
    [.84,'#44051a00'],[.872,'#3c081e5a'],[.89,'#ffcfaa29'],[1,'#510c2a22']]))
  c.lineCap='round'
  for(let x=-64;x<67;x+=11){
    line(c,'M'+x+' 470 l'+(-x*.1)+' 70','#4d071c60',4.4)
    line(c,'M'+(x+4)+' 470 l'+(-x*.1)+' 70','#ffbaa835',2.4)
  }
  line(c,'M-68 459 Q0 474 65 459','#7e112b',4)
  line(c,'M-68 462 Q0 477 65 462','#ffaf7336',2.3)
  line(c,arm,'#5f0b2444',5)
  c.restore()
}
function trunk(c) {
  c.save()
  c.shadowColor='#270815a0'; c.shadowBlur=20; c.shadowOffsetY=7
  paint(c,torso,wine); c.restore()
  c.save(); c.clip(new Path2D(torso))
  for(let y=-3;y<=101;y++) for(let x=-36;x<=36;x++){
    const j=(noise(x,y)-.5)*.65
    stamp(c,500+8*x+.65*Math.sin(x*.41+y*.17)+j,80+7.62*y-15*(x/33)**2+1.3*Math.sin(.27*x+.02*y)+j,8.06,7.74,colorAt(x,y))
  }
  paint(c,torso,gradient(c,215,0,785,0,[
    [0,'#4a001b94'],[.05,'#49041e48'],[.11,'#ffbfa91a'],[.20,'#3b112402'],
    [.31,'#ff9c9f21'],[.47,'#52112a06'],[.53,'#540d2619'],[.59,'#ffd7b716'],
    [.74,'#ffceb00a'],[.84,'#4b0f222f'],[.90,'#ffc4a216'],[.98,'#5c001f5a'],[1,'#54091d75']]))
  paint(c,torso,gradient(c,0,70,0,824,[
    [0,'#ffdbbb30'],[.18,'#ffcf9503'],[.77,'#9b092908'],[.88,'#32021935'],
    [.89,'#ffbba320'],[.98,'#71031800'],[1,'#510e2830']]))
  // Two-ply hem and finely ribbed lower edge.
  for(let i=-24;i<=24;i++){
    const x=i*11.3, curve=-((i/24)**2)*17
    line(c,'M'+(500+x)+' '+(744+curve)+' L'+(500+x*.99)+' '+(823+curve),'#54091e54',4)
    line(c,'M'+(504+x)+' '+(744+curve)+' L'+(504+x*.99)+' '+(823+curve),'#ffc19e42',2)
  }
  line(c,'M227 723 Q500 763 773 723','#78112677',5)
  line(c,'M227 726 Q500 766 773 726','#ffbea248',2.7)
  line(c,torso,'#59112b50',6)
  c.restore()
}
function neck(c) {
  const outer='M363 85 C397 35 600 35 637 85 C626 210 374 210 363 85Z'
  const hollow='M394 87 C437 65 563 65 606 87 C593 153 407 153 394 87Z'
  c.save()
  c.shadowColor='#39051995'; c.shadowBlur=20; c.shadowOffsetY=15
  paint(c,outer,deep)
  c.restore()
  c.save()
  c.lineCap='round'
  paint(c,outer,gradient(c,0,50,0,175,[[0,'#eb4b4a'],[.21,wine],[.4,deep],[.8,'#e33137'],[1,wine]]))
  c.save();c.clip(new Path2D(outer))
  for(let i=-20;i<=20;i++){
    line(c,'M'+(500+i*6.8)+' 47 L'+(500+i*6.35)+' 92','#62042177',3.5)
    line(c,'M'+(502+i*6.8)+' 47 L'+(502+i*6.35)+' 92','#ff877176',1.3)
  }
  c.restore()
  paint(c,hollow,gradient(c,0,75,0,140,[[0,'#3e1123'],[.7,'#7b1124'],[1,'#9e1627']]))
  line(c,hollow,'#621226',3)
  c.save()
  c.clip(new Path2D(hollow))
  // The cream cotton tag tucked under the seam carries the eight-point mark.
  const tag='M476 70 Q500 68 524 70 L522 108 Q500 111 478 108Z'
  c.shadowColor='#260314ae'; c.shadowBlur=6; c.shadowOffsetY=5
  paint(c,tag,gradient(c,0,73,0,110,[[0,'#be896b'],[.34,'#ffe8bc'],[1,'#ffe5b0']]))
  c.shadowColor='transparent'
  c.translate(500,92)
  for(let i=0;i<8;i++){
    c.rotate(Math.PI/4)
    paint(c,'M0 -13 L3 -8 L0 -3 L-3 -8Z',wine)
  }
  c.restore()
  // Distribute the collar ribs along an ellipse to keep the sides round.
  for(let i=0;i<=42;i++){
    const t=(i/42)*Math.PI, x=Math.cos(t), y=Math.sin(t)
    const p='M'+(500+x*106)+' '+(85+y*46)+' L'+(500+x*136)+' '+(84+y*88)
    line(c,p,deep,10.4); line(c,p,i%2?'#c52335':'#e93637',10.1)
    c.save();c.translate(-1.6,-.3);line(c,p,i%2?'#ff776178':'#ffb79274',2.7)
    c.setLineDash([1.1,2.5]);line(c,p,'#ffebbd42',5.5);c.restore()
  }
  c.save()
  c.clip(new Path2D(outer))
  const lower=new Path2D(outer)
  lower.addPath(new Path2D(hollow))
  c.fillStyle=gradient(c,355,0,645,0,[[0,'#3c092870'],[.18,'#ff8d6e1a'],[.49,'#f42a2900'],[.81,'#7e052413'],[1,'#610b2266']])
  c.fill(lower,'evenodd')
  c.restore()
  line(c,'M394 84 C407 147 593 147 606 84','#ff8170a1',2.1)
  c.restore()
}
let body
function getBody(){
  if(!body){
    body=surface(2000,1760)
    const c=body.getContext('2d')
    c.scale(2,2); sleeve(c,false);sleeve(c,true);trunk(c);neck(c)
  }
  return body
}
const patchCache=new Map()
function badge(index,status) {
  const symbol=status==='reviewed'?'check':status==='empty'?'empty':motifs[index%6]
  const key=status+symbol
  if(patchCache.has(key)) return patchCache.get(key)
  const a=surface(302), c=a.getContext('2d')
  c.translate(151,151); c.scale(2,2)
  const [bg,fg,rim]=hues[status]||hues.quiet
  const form=new Path2D()
  form.roundRect(-68,-68,136,136,21)
  paint(c,form,bg);line(c,form,deep,9)
  c.save();c.clip(form)
  for(let y=-8;y<=8;y++) for(let x=-8;x<=8;x++){
    const pixel=charts[symbol]?.[y+6]?.[x+6]
    const tone=pixel==='x'?fg:pixel==='o'?(status==='urgent'?'#ffae83':'#ec2c32'):bg
    stamp(c,x*8.1,y*8.05,8.22,8.17,tone)
  }
  paint(c,form,gradient(c,-65,-65,70,67,[[0,'#fff5d21d'],[.3,'#ffffdb08'],[.85,'#5021260b'],[1,'#30152a20']]))
  c.restore()
  c.lineCap='round'; line(c,form,'#69142d',7.8);line(c,form,rim,5)
  const inset=new Path2D()
  inset.roundRect(-59,-59,118,118,16)
  c.setLineDash([5.5,6.5]);line(c,inset,status==='urgent'||status==='reviewed'?'#fff2c990':'#9256339c',2.8)
  c.setLineDash([])
  c.save();c.translate(-.8,-1.5);line(c,form,'#ffeba197',1.2);c.restore()
  patchCache.set(key,a)
  return a
}
function patch(c,i,status,active){
  const [x,y]=center(i)
  c.save();c.translate(x,y)
  c.shadowColor=active?'#ffe696bc':'#39061aa3'
  c.shadowOffsetY=active?0:7;c.shadowBlur=active?39:9
  c.drawImage(badge(i,status),-75.5,-75.5,151,151)
  if(status==='urgent'){
    c.shadowColor='transparent'
    c.translate(55,-55)
    circle(c,0,2,16,'#631329')
    circle(c,0,0,14,'#ffeaa5')
    circle(c,0,0,11,'#d61e30')
    line(c,'M0 -7 V2','#fff4e2',4)
    circle(c,0,6,2.1,'#fff4e2')
    c.translate(-55,55)
  }
  if(active){
    c.shadowColor='transparent'
    const rim=new Path2D();rim.roundRect(-71,-71,142,142,23)
    line(c,rim,'#ffe8a3',4.8)
    sparkle(c,-61,-62,17,'#fffddd')
  }
  c.restore()
}
function sparkle(c,x,y,r,color) {
  c.save(); c.translate(x,y);c.scale(r,r)
  paint(c,'M0 -1 Q.08 -.08 .83 0 Q.08 .08 0 1 Q-.08 .08 -.83 0 Q-.08 -.08 0 -1Z',color)
  c.restore()
}
const colors=['#ffca45','#4df5bd','#ff6665','#ffee91','#ff912e','#60eaff']
const lanterns=[]
let garland
function swag(c,from,control,end,count,offset){
  const [x,y]=from, [cx,cy]=control, [ex,ey]=end
  const cord='M'+x+' '+y+' Q'+cx+' '+cy+' '+ex+' '+ey
  c.save()
  c.translate(1,3);line(c,cord,'#320a1d6a',7)
  c.restore()
  line(c,cord,'#0e2e2a',5.6); line(c,cord,'#22634c',3.8)
  c.setLineDash([3,6]);line(c,cord,'#ecbc58',2.1);c.setLineDash([])
  for(let i=0;i<count;i++){
    const t=(i+.5)/count,u=1-t
    const px=x*u*u+2*cx*t*u+ex*t*t,py=y*u*u+2*cy*t*u+ey*t*t
    const angle=Math.atan2((cy-y)*u+(ey-cy)*t,(cx-x)*u+(ex-cx)*t)*.66+.21*Math.cos((i+offset)*2)
    const k=i+offset,col=colors[k%colors.length]
    c.save();c.translate(px,py);c.rotate(angle)
    const g=c.createRadialGradient(0,20,5,0,20,44)
    g.addColorStop(0,col+'b8');g.addColorStop(.38,col+'61');g.addColorStop(1,col+'00')
    circle(c,0,20,44,g)
    paint(c,'M-6 -2 H6 L8 11 H-8Z','#102e27')
    line(c,'M-6 2 H6 M-7 6 H7','#678069',2)
    const glass='M-6 9 Q-13 18 -8 28 Q0 43 8 28 Q13 18 6 9Z'
    const shade=c.createRadialGradient(-2,19,.6,0,19,15)
    shade.addColorStop(0,'#fffff5');shade.addColorStop(.33,'#fff9d9');shade.addColorStop(.68,col);shade.addColorStop(1,col+'dc')
    paint(c,glass,shade); line(c,glass,'#fff4d7b2',1.7)
    line(c,'M-4 11 Q-8 15 -7 20','#fffff0',1.8)
    c.restore()
    lanterns.push({x:px-Math.sin(angle)*21,y:py+Math.cos(angle)*21,col,k})
  }
}
function getLights() {
  if(!garland){
    garland=surface(2000,1760)
    const c=garland.getContext('2d')
    c.scale(2,2); c.lineCap='round'
    swag(c,[194,205],[340,285],[500,244],6,1)
    swag(c,[500,244],[660,285],[806,205],6,7)
    for(const [x,y] of [[194,205],[500,244],[806,205]]){
      circle(c,x,y,6.5,'#673725');circle(c,x,y-1,5.5,'#ffbb49');circle(c,x-2,y-2,2.5,'#fff0bb')
    }
    for(const x of [-1,1]){
      sparkle(c,500+x*360,95,18,'#f9d57f')
      sparkle(c,500+x*384,116,8,'#fff0bb')
      sparkle(c,500+x*346,719,16,'#fff0bb')
      sparkle(c,500+x*317,748,7,'#ffcd77')
    }
  }
  return garland
}
function overlay(parent,attrs) {
  const layer=document.createElement('span')
  layer.setAttribute('aria-hidden','true')
  Object.assign(layer.style,{position:'absolute',display:'block',pointerEvents:'none'},attrs)
  parent.appendChild(layer)
  return layer
}
const layers=new WeakMap()
// Browser-composited opacity animations leave the large canvas completely idle.
// The bulbs still have light in a still export and with reduced motion enabled.
function effects(canvas,items,lights){
  const parent=canvas.parentElement
  if(!parent?.classList.contains('loom')) return
  let layer=layers.get(canvas)
  if(!layer){
    const field=overlay(parent,{inset:'0'})
    const halo=overlay(parent,{width:'14.3%',height:'16.25%',borderRadius:'17%',opacity:'0',
      background:'radial-gradient(circle at 28% 24%,#fffdea21,transparent 70%)',
      boxShadow:'0 0 0 1.8px #fff9cf,0 0 18px 5px #ffc5517a',transform:'translate(-50%,-50%)'})
    layer={field,halo,items,lights:false,mq:matchMedia('(prefers-reduced-motion: reduce)')}
    layers.set(canvas,layer)
    const lightUp=target=>{
      const btn=target?.closest?.('[data-action="detail"]')
      const key=btn?.classList.contains('patch')&&!parent.contains(btn)?null:btn?.dataset.key
      const index=key?layer.items.findIndex(i=>i.key===key):-1
      if(index<0||index>=6){halo.style.opacity='0';return}
      const [x,y]=center(index)
      Object.assign(halo.style,{left:x/10+'%',top:y/8.8+'%',opacity:'1'})
    }
    document.addEventListener('pointerover',e=>lightUp(e.target))
    document.addEventListener('focusin',e=>lightUp(e.target))
    document.addEventListener('pointerout',e=>{if(!e.relatedTarget)lightUp(null)})
    document.addEventListener('focusout',e=>{if(!e.relatedTarget)lightUp(null)})
    layer.mq.addEventListener('change',()=>pulse(layer))
  }
  const changed=items.map((item,i)=>item.status!==layer.items[i]?.status||item.key!==layer.items[i]?.key)
  const redraw=layer.lights!==lights||items.length!==layer.items.length||changed.some(Boolean)
  const reviewed=changed.findIndex(Boolean)
  const sparkleOnce=reviewed>=0 && reviewed<6 && changed.filter(Boolean).length===1 &&
    items[reviewed].key===layer.items[reviewed]?.key && items[reviewed].status==='reviewed'
  layer.items=items; layer.halo.style.opacity='0'
  if(redraw){
    layer.lights=lights
    pulse(layer)
    if(!layer.mq.matches && lights && sparkleOnce) celebrate(layer.field,reviewed)
  }
}
function celebrate(parent,index) {
  const [x,y]=center(index)
  for(let i=0;i<5;i++){
    const t=2*Math.PI*i/5, dx=Math.cos(t),dy=Math.sin(t)
    const mark=overlay(parent,{left:(x+45*dx)/10+'%',top:(y+45*dy)/8.8+'%',width:i%2?'2.6%':'3.2%',aspectRatio:'1',
      background:i%2?'#fffde2':'#ffe37c',clipPath:'polygon(50% 0,61% 39%,100% 50%,61% 61%,50% 100%,39% 61%,0 50%,39% 39%)'})
    const path=[0,1,2].map(n=>({
      opacity:[0,1,0][n],
      transform:'translate('+(-50+dx*n*135)+'%,'+(-50+dy*n*135)+'%) rotate('+(42*n)+'deg) scale('+[.36,1.2,.55][n]+')'
    }))
    const twinkle=mark.animate(path,{duration:550+i*35,easing:'ease-out'})
    twinkle.onfinish=()=>mark.remove()
  }
}
function pulse(layer) {
  layer.field.replaceChildren()
  if(!layer.lights||layer.mq.matches) return
  layer.items.slice(0,6).forEach((i,n)=>{
    if(i.status!=='urgent') return
    const [x,y]=center(n)
    const gleam=overlay(layer.field,{left:(x+55)/10+'%',top:(y-55)/8.8+'%',width:'3.1%',aspectRatio:'1',
      borderRadius:'50%',boxShadow:'0 0 2px 1px #fffac9,0 0 12px 4px #ffdd5a'})
    gleam.animate([{opacity:.08,transform:'translate(-50%,-50%)'},{opacity:1,transform:'translate(-50%,-50%)'}],
      {duration:1180,delay:-n*380,iterations:Infinity,direction:'alternate',easing:'ease-in-out'})
  })
  for(const {x,y,col,k} of lanterns){
    const glint=overlay(layer.field,{left:x/10+'%',top:y/8.8+'%',width:'10%',aspectRatio:'1',
      background:'radial-gradient(circle,#fffef2 0%, '+col+'8f 22%, '+col+'00 67%)'})
    glint.animate([
      {opacity:.05,transform:'translate(-50%,-50%) scale(.66)'},
      {opacity:.61,transform:'translate(-50%,-50%) scale(1.1)'}
    ],{duration:1250+(k%3)*220,delay:-k*287,iterations:Infinity,direction:'alternate',easing:'ease-in-out'})
  }
}
export function sweater(canvas,items,selected,lights=false){
  const c=canvas.getContext('2d')
  c.clearRect(0,0,canvas.width,canvas.height)
  c.drawImage(getBody(),0,0)
  c.save();c.scale(2,2)
  for(let i=0;i<6;i++) patch(c,i,items[i]?.status||'empty',!!items[i]&&items[i].key===selected)
  c.restore()
  if(lights) c.drawImage(getLights(),0,0)
  effects(canvas,items,lights)
}
export function emblem(index,status){
  const c=surface(150)
  c.getContext('2d').drawImage(badge(index,status),0,0,150,150)
  return c
}
