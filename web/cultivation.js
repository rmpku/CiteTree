// A citation travels as a paper on the way out and a numbered reference on the way back.
// The orbit is a circle in local coordinates. Undo the rotation and foreshortening
// on each portrait so it stays upright and keeps its proportions.
function cultivation() {
  const turn = 36
  // Flatten only the trajectory. Each traveller reverses both scale factors.
  const stretch = 1.54
  const squeeze = .65
  const orbit = (index, content) => {
    const angle = index * 120 - 100
    const spin = sign => `<animateTransform attributeName="transform" type="rotate" from="${angle*sign}" to="${(angle+360)*sign}" dur="${turn}s" repeatCount="indefinite"/>`
    const upright = art => `<g>${spin(-1)}<g transform="scale(${1/stretch} ${1/squeeze})">${art}</g></g>`
    const packet = back => {
      const path = back ? 'M229 0 Q115 180 0 0' : 'M0 0 Q115 -180 229 0'
      const begin = -(index*4/3+(back?2.25:1.6))
      const graphic = back ? `<rect x="-18" y="-12" width="36" height="24" rx="7" fill="#116c5c" stroke="#fbfff3" stroke-width="1.6"/>
        <text y="5" text-anchor="middle" font-family="Georgia,serif" font-weight="bold" font-size="15" fill="white">[${index+1}]</text>` :
        `<g transform="rotate(-12)"><rect x="-11" y="-14" width="22" height="28" rx="3" fill="white" stroke="#51ad96" stroke-width="1.3"/>
        <path d="M-6 -7H2M-6 -1H6M-6 5H4" stroke="#309884" stroke-linecap="round" stroke-width="2.4"/><path d="M4 -13L10 -7H4Z" fill="#dfad49"/></g>`
      return `<g>
        <animateMotion path="${path}" dur="4s" begin="${begin}s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="0;.18;.28;.72;.82;1" dur="4s" begin="${begin}s" repeatCount="indefinite"/>
        ${upright(graphic)}
      </g>`
    }
    if (content === 'tracks') return `<g>${spin(1)}
      <path d="M0 0Q115 -180 229 0Q115 180 0 0" fill="none" stroke="#3aab91" stroke-width="2" stroke-dasharray="5 6" opacity=".79">
        <animate attributeName="stroke-dashoffset" from="0" to="-44" dur="2.3s" repeatCount="indefinite"/>
      </path>
      <path d="M0 0L229 0" stroke="#edbb5e" stroke-width="1.6" opacity=".7"/>
      <circle r="5" fill="#ffd05b" stroke="white" stroke-width="2">
        <animate attributeName="cx" values="35;201;35" begin="-${index*.65}s" dur="3.6s" repeatCount="indefinite"/>
      </circle>
      ${packet(false)}${packet(true)}
    </g>`
    return `<g>${spin(1)}<g transform="translate(229 0)">${upright(content)}</g></g>`
  }
  const ring = parts => `<g transform="translate(344 241) scale(${stretch} ${squeeze})">${parts.map((art,i)=>orbit(i,art)).join('')}</g>`
  // The portraits share one transparent sheet. Follow the edge of the reader's
  // ribbon where it passes close to the elder's sleeve.
  const masters = [
    { center: 162, glints: [[41,46], [54,36]], outline: '0,0 324,0 324,334 0,334' },
    { center: 493, glints: [[39,17], [-50,-50]], outline: '324,0 655,0 655,227 665,258 656,290 656,334 324,334' },
    { center: 830, glints: [[62,-26], [74,-36]], outline: '655,0 1000,0 1000,334 656,334 656,290 665,258 655,227' }
  ]
  const portraits = masters.map(({center,glints},i) => `<g>
    <animateTransform attributeName="transform" type="translate" values="0 -2;0 2;0 -2" dur="4s" begin="-${i*1.25}s" calcMode="spline" keySplines=".42 0 .58 1;.42 0 .58 1" repeatCount="indefinite"/>
    <g transform="scale(.51) translate(-${center} -166.67)" clip-path="url(#ctMaster${i})">
      <use href="#ctPortraits"/>
    </g>
    ${glints.map(([x,y],j)=>`<g transform="translate(${x} ${y}) scale(${j ? .42 : .8})">
      <use href="#ctSpark"/>
      <animate attributeName="opacity" values="0;0;1;0;0" keyTimes="0;.1;.25;.53;1" begin="-${i+j*.6}s" dur="3s" repeatCount="indefinite"/>
    </g>`).join('')}
  </g>`)
  const mirror = paths => `<g>${paths}</g><g transform="scale(-1 1)">${paths}</g>`
  // The two grip points share the shaft's pivot. The sleeves follow those
  // grip points while the student bends at the hips and keeps both feet planted.
  const timing = 'dur="2s" keyTimes="0;.36;.52;.62;1" calcMode="spline" keySplines=".25 0 .4 1;.6 0 .85 .5;.3 0 .6 1;.2 .6 .4 1" repeatCount="indefinite"'
  const impact = Array.from({length:9},(_,i)=>{
    const x= (i%2?1:-1)*(12+i*3), y= -12 - (i*11)%34
    return `<path d="M-3 0L0 -4 4 0 0 3Z" fill="${['#cb8a48','#ffc43d','#4aa584'][i%3]}">
      <animateMotion path="M0 0Q${x*.68} ${y*1.8} ${x} 5" dur="2s" keyPoints="0;0;1;1" keyTimes="0;.52;.86;1" calcMode="linear" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="0;.51;.53;.65;.85;1" dur="2s" repeatCount="indefinite"/>
    </path>`
  }).join('')
  const student = `<g transform="translate(344 241) scale(.72)">
    <ellipse cy="56" rx="91" ry="16" opacity=".14" fill="#175b51"/>
    <!-- A little island of books -->
    <path d="M-82 43L-63 66 -37 64 -14 79 6 71 20 74 49 62 67 63 86 40Z" fill="#946341"/>
    <path d="M-80 43L-38 52 -37 64 -61 59ZM-29 58L-5 59 -14 79ZM12 54L39 59 20 74ZM57 52L80 43 68 60Z" fill="#bb8754"/>
    <path d="M-85 45Q-91 38 -65 35L-39 28 32 31 61 36 86 34Q97 46 67 53L51 51 33 59 -11 56 -31 60 -48 53 -71 55Z" fill="#4d9c68"/>
    <ellipse cy="42" rx="79" ry="12" fill="#b3d66b"/>
    <path d="M23 49L34 36 45 39 56 31 73 38 83 46 54 49Z" fill="#b9824c"/>
    <path d="M28 44L37 38 45 41 39 45M50 39L59 33 69 40Z" fill="#ecc27b"/>
    <g transform="translate(-68 31) rotate(-5)">
      <rect x="-14" y="4" width="34" height="9" rx="2" fill="#1f7673"/><path d="M-10 8H20" stroke="#fff2cb" stroke-width="4"/>
      <rect x="-9" y="-5" width="31" height="9" rx="2" fill="#bd713d"/><path d="M-6 0H22" stroke="#fff4dc" stroke-width="4"/>
      <path d="M3 -5Q-9 -7 -10 -21Q3 -20 3 -5M4 -6Q4 -23 16 -25Q17 -12 4 -6" fill="#269665"/>
    </g>
    <ellipse cx="-17" cy="42" rx="36" ry="5" fill="#417955" opacity=".6"/>
    <!-- Frayed hems, bare ankles and a pair of worn straw sandals -->
    <g fill="#e2ae7f" stroke="#7f593a" stroke-linejoin="round" stroke-width="1.5">
      <path d="M-39 20L-30 26 -41 37Q-32 37 -32 42L-54 42 -49 34Z"/>
      <path d="M-6 24L4 22 6 36Q17 36 16 42H-6Z"/>
    </g>
    <path d="M-55 42H-31M-8 42H17" fill="none" stroke="#644330" stroke-width="4" stroke-linecap="round"/>
    <path d="M-50 34L-43 41M4 41L9 36M-6 31L5 29" stroke="#957248" stroke-width="2.5"/>
    <path d="M-36 8L-8 8 6 18 5 30 1 25 -3 29 -6 24 -11 28 -12 23 -25 22 -31 32 -33 26 -37 29 -38 24 -45 27Z" fill="#595453" stroke="#3b322c" stroke-width="1.7"/>
    <path d="M-7 18L1 17 2 23 -6 24Z" fill="#b99265" stroke="#ebca95" stroke-dasharray="2 2"/>
    <path fill="none" stroke="#765134" stroke-width="12" stroke-linecap="round" d="M-14 -8Q-4 8 17 -7">
      <animate attributeName="d" values="M-14 -8Q-4 8 17 -7;M-21 -9Q-6 -1 7 -18;M-6 -3Q0 13 20 6;M-6 -3Q0 13 20 6;M-14 -8Q-4 8 17 -7" ${timing}/>
    </path>
    <g>
      <animateTransform attributeName="transform" type="rotate" values="6 -22 14;-13 -22 14;26 -22 14;21 -22 14;6 -22 14" ${timing}/>
      <g transform="translate(-47 -3) rotate(-19)">
        <path d="M-6 2L-8 -17 4 -18 7 2M2 3L6 -13 13 -10 11 6" fill="#fff1c4" stroke="#97744a" stroke-width="1.7"/>
        <path d="M-6 -14H1M-5 -10H1" stroke="#987448" stroke-width="1.4"/>
        <path d="M-12 -5L11 -4 10 18 -8 15Z" fill="#b58047" stroke="#6e4123" stroke-width="2"/>
        <path d="M-11 0H10M-10 7H10M-8 12H10M-5 -3L-3 15M2 -3L3 16" stroke="#725031" fill="none" stroke-width="1.5"/>
      </g>
      <path d="M-35 -15Q-19 -20 -9 -7L-1 20 -8 17 -9 24 -16 18 -22 24 -25 17 -31 22 -36 15 -46 20 -42 7Z" fill="#937251" stroke="#553c2c" stroke-width="2" stroke-linejoin="round"/>
      <path d="M-40 -7L-36 12 -44 10ZM-10 -4L-5 10 -16 3Z" fill="#614636"/>
      <path d="M-42 7Q-33 12 -5 10" stroke="#554130" stroke-width="3" fill="none"/>
      <path d="M-39 1L-27 5 -31 16 -43 12Z" fill="#416e73" stroke="#ffefc3" stroke-dasharray="2 2" stroke-width="1.5"/>
      <path d="M-35 -9Q-50 4 -70 0L-66 5 -74 9 -59 8 -65 11Q-48 14 -31 -4" fill="#ae542d"/>
      <path d="M-37 -7Q-26 1 -9 -6L-11 -14H-35Z" fill="#c67042"/>
      <g transform="translate(-22 -19) scale(.72)">
        <path d="M-31 0L-43 -20 -52 -19 -43 -39 -51 -51 -38 -50 -44 -59 -14 -56 -24 -70 -5 -63 9 -72 12 -61 35 -62 30 -54 49 -45 39 -40 43 -22 35 -24 31 -9Z" fill="#3d302e"/>
        <path d="M-33 -34L-30 -10Q-28 10 -4 14Q20 17 30 -7L32 -34 5 -48Z" fill="url(#ctFace)" stroke="#915533" stroke-width="1.7"/>
        ${mirror(`<path d="M6 -25Q11 -18 24 -18" stroke="#493630" stroke-width="3.8" stroke-linecap="round" fill="none"/>
        <ellipse cx="15" cy="-8" rx="7.5" ry="8" fill="#fffaf1"/>
        <ellipse cx="16" cy="-8" rx="5.6" ry="7" fill="#402f2a"/>
        <circle cx="14" cy="-11" r="2.3" fill="white"/>
        <path d="M5 -10Q14 -19 24 -12" fill="none" stroke="#412f2e" stroke-width="2.5"/>
        <path d="M9 -2Q14 1 22 -3" fill="none" stroke="#53b7da" stroke-width="2.4"/>
        <path d="M17 2L16 5M22 0L20 4M26 -3L25 0" stroke="#93583b" stroke-width="1.6"/>`)}
        <path d="M-7 8Q0 -1 7 8Z" fill="#88382b" stroke="#632d22" stroke-width="1.4"/>
        <path d="M-35 -3L-46 -33 -39 -31Q-34 -61 1 -57L20 -56 38 -39 36 -16 28 -26 27 -21 15 -39 15 -30 4 -37 -6 -23 -9 -33 -24 -19 -21 -30Z" fill="#3a302d"/>
        <path d="M-34 -39L-21 -51 -6 -54 -23 -44 -18 -45Z" fill="#745446"/>
        <path d="M-39 -37Q-14 -44 34 -44L35 -37 14 -40 4 -38 9 -35 -25 -34 -37 -29Z" fill="#ab7652"/>
        <path d="M-26 -38L-24 -32M-20 -39L-18 -33" stroke="#f6deb4" stroke-width="2"/>
        <path d="M-32 -20Q-46 -4 -35 -2Q-26 -2 -32 -20" fill="#79d9f4" stroke="white" stroke-width="1.7">
          <animateTransform attributeName="transform" type="translate" values="0 -4;0 0;0 7;0 -4" keyTimes="0;.53;.9;1" dur="2s" repeatCount="indefinite"/>
        </path>
      </g>
    </g>
    <g transform="translate(-2 3)">
      <animateTransform attributeName="transform" type="rotate" values="-26 0 0;-66 0 0;8 0 0;6 0 0;-26 0 0" ${timing}/>
      <path d="M-20 0H65" stroke="#744828" stroke-width="7" stroke-linecap="round"/>
      <path d="M-20 -1H65" stroke="#d79b53" stroke-width="3.2" stroke-linecap="round"/>
      <path d="M52 -7L65 -8 64 5 68 31 48 31 54 5Z" fill="url(#ctArmor)" stroke="#182e38" stroke-width="1.8"/>
      <path d="M49 27L67 25 68 31H48Z" fill="#bfdada"/><path d="M55 -4L62 -5 61 7 57 22Z" fill="#709190"/>
      <path d="M46 -4V4M41 -4V4" stroke="#ffe397" stroke-width="3"/>
      <rect x="16" y="-6" width="12" height="12" rx="5" fill="url(#ctFace)" stroke="#935934" stroke-width="1.4"/>
    </g>
    <path d="M-32 -4Q-31 10 -5 4" fill="none" stroke="#b18c65" stroke-width="11" stroke-linecap="round">
      <animate attributeName="d" values="M-32 -4Q-31 10 -5 4;M-36 -2Q-24 17 -5 4;M-22 -8Q-23 4 -5 4;M-22 -8Q-23 4 -5 4;M-32 -4Q-31 10 -5 4" ${timing}/>
    </path>
    <path d="M-16 -1L-8 0 -7 8 -11 12 -12 8 -16 10Z" stroke="#66442d" fill="#866346"/>
    <path d="M-14 2L-10 3M-15 5L-10 6" stroke="#f1d9a6" stroke-width="1.3"/>
    <circle cx="-3" cy="3" r="6.8" fill="url(#ctFace)" stroke="#99552c" stroke-width="1.35"/>
    <g transform="translate(53 39)">
      ${impact}
      <g><animateTransform attributeName="transform" type="scale" values="0;0;1.7;0;0" keyTimes="0;.5;.54;.68;1" dur="2s" repeatCount="indefinite"/>
        <use href="#ctSpark"/>
      </g>
      <g><animateMotion path="M0 0 Q73 -47 14 -98" dur="2s" keyPoints="0;0;1" keyTimes="0;.54;1" calcMode="linear" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;.54;.63;.84;1" dur="2s" repeatCount="indefinite"/>
        <g transform="rotate(17)"><rect x="-10" y="-12" width="20" height="24" rx="3" fill="#fff" stroke="#46a489" stroke-width="1.5"/>
        <path d="M-5 -5H3M-5 0H5M-5 5H2" stroke="#298770" stroke-width="2.5"/></g>
      </g>
    </g>
  </g>`
  return `<div class="cultivation" role="group" aria-label="${t('论文引用动画','Citation animation')}">
  <svg class="cult-art" xmlns="http://www.w3.org/2000/svg" viewBox="-110 -4 908 490" role="img" aria-label="${t('三位宗师环绕着穿补丁衣、背旧书篓、挥锄挖掘论文的科研新人，论文飞向学者，引用编号传回中心。','Three grandmasters orbit a junior researcher in patched clothes digging up papers. Papers travel out and numbered citations return.')}">
  <defs>
    <image id="ctPortraits" href="masters.webp" width="1000" height="333.333"/>
    ${masters.map(({outline},i)=>`<clipPath id="ctMaster${i}"><polygon points="${outline}"/></clipPath>`).join('')}
    ${[
      ['Armor','#567b87','#203e53','#0c2234'],['Face','#f5b17d','#ffdfbd','#fff0d8']
    ].map(([id,a,b,c])=>`<linearGradient id="ct${id}" x2=".25" y2="1"><stop stop-color="${a}"/><stop offset=".56" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient>`).join('')}
    <radialGradient id="ctHaze"><stop stop-color="#fff8c8"/><stop offset="1" stop-color="#b9ead7" stop-opacity=".22"/></radialGradient>
    <path id="ctSpark" d="M0 -12Q1 -1 10 0Q1 1 0 12Q-1 1 -10 0Q-1 -1 0 -12Z" fill="#ffbd45" stroke="#fff8dd" stroke-width="1.4"/>
  </defs>
  <ellipse cx="344" cy="241" rx="432" ry="177" fill="url(#ctHaze)"/>
  <g fill="none" stroke="#68b69a">
    <ellipse cx="344" cy="241" rx="${229*stretch}" ry="${229*squeeze}" stroke-width="2" opacity=".73"/>
    <ellipse cx="344" cy="241" rx="${254*stretch}" ry="${254*squeeze}" stroke-dasharray="3 8" stroke-width="1.5"/>
    <circle cx="344" cy="241" r="74" fill="#fffcdb" fill-opacity=".42" stroke="#cea756" stroke-dasharray="3 7"/>
  </g>
  ${Array.from({length:12},(_,i)=>`<circle cx="${344+229*stretch*Math.cos(i*Math.PI/6)}" cy="${241+229*squeeze*Math.sin(i*Math.PI/6)}" r="4.5" fill="${i%3?'#59b59c':'#efa736'}" stroke="white" stroke-width="2"/>`).join('')}
  ${ring(['tracks','tracks','tracks'])}
  ${student}
  ${ring(portraits)}
  </svg>
  <button class="cult-toggle" onclick="toggleCultivation(this)"></button></div>`
}

function toggleCultivation(btn, initial=false){
  const art=btn.previousElementSibling
  const paused=initial ? matchMedia('(prefers-reduced-motion: reduce)').matches : !art.animationsPaused()
  if(paused)art.pauseAnimations()
  else art.unpauseAnimations()
  const label=paused?t('播放动画','Play animation'):t('暂停动画','Pause animation')
  btn.title=label
  btn.setAttribute('aria-label',label)
  btn.innerHTML='<svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="'+(paused?'M4 2L14 8 4 14Z':'M3 2H6V14H3ZM10 2H13V14H10Z')+'"/></svg>'
}
