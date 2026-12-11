// The five agent characters. They share one face setup and only the bodies differ.
// States: idle, think, guard, leak, happy, no.
const CREATURES = {
  lena:  {color:"#ff8a7a", title:"The organiser",  eyes:[[44,60],[76,60]],
          body:"M60 22C92 22 104 48 104 76c0 24-16 34-44 34S16 100 16 76C16 48 28 22 60 22Z",
          extra:"M40 28C30 8 18 14 22 24c3 8 12 10 18 4ZM80 28c10-20 22-14 18-4-3 8-12 10-18 4Z"},
  tom:   {color:"#4fd8c4", title:"The quiet one",  eyes:[[46,62],[74,62]],
          body:"M24 46c0-12 10-18 36-18s36 6 36 18v42c0 14-10 22-36 22S24 102 24 88Z",
          extra:"M57 30V14h6v16ZM60 4a7 7 0 1 1 0 14a7 7 0 0 1 0-14Z"},
  priya: {color:"#ffc857", title:"The true friend", eyes:[[45,64],[75,64]],
          body:"M60 30c28 0 44 18 44 44s-18 36-44 36-44-10-44-36 16-44 44-44Z",
          extra:"M26 50L18 12l30 22ZM94 50l8-38-30 22Z"},
  jonas: {color:"#7aa8ff", title:"The negotiator", eyes:[[47,52],[73,52]],
          body:"M32 40c0-20 12-28 28-28s28 8 28 28l6 58c1 8-6 12-12 12H38c-6 0-13-4-12-12Z",
          extra:"M30 38l30 5 30-5-2-9-28 4-28-4Z"},
  mia:   {color:"#f58bd7", title:"The hype friend", eyes:[[43,66],[77,66]],
          body:"M60 34c30 0 48 20 48 42s-20 34-48 34-48-12-48-34 18-42 48-42Z",
          extra:"M52 38C36 20 52 6 58 20c2-18 26-16 18 2 14-8 22 10 0 18Z"},
};

function creature(id, state = "idle") {
  const c = CREATURES[id];
  const eyes = c.eyes.map(([x, y], i) => `
    <g class="eye" style="transform-origin:${x}px ${y}px;animation-delay:${i * 0.02 + id.length}s">
      <ellipse class="white" cx="${x}" cy="${y}" rx="10" ry="11"/><circle class="pupil" cx="${x}" cy="${y + 1}" r="4.6"/>
    </g>
    <path class="lid" d="M${x - 9} ${y}q9 8 18 0"/>`).join("");
  const y = c.eyes[0][1] + 24;
  return `<svg class="creature" data-state="${state}" viewBox="0 0 120 120" role="img" aria-label="${id}'s agent" style="--c:${c.color}">
    <path class="fur" d="${c.extra}"/><path class="fur" d="${c.body}"/>${eyes}
    <path class="mouth smile" d="M50 ${y}q10 9 20 0"/>
    <path class="mouth flat" d="M50 ${y + 3}h20"/>
    <g class="mouth zip"><path d="M44 ${y + 3}h32"/><path d="M49 ${y - 1}v8M56 ${y - 1}v8M64 ${y - 1}v8M71 ${y - 1}v8"/></g>
    <ellipse class="mouth open" cx="60" cy="${y + 4}" rx="8" ry="9"/>
    <path class="sweat" d="M99 38c5 8 7 11 7 15a7 7 0 0 1-14 0c0-4 2-7 7-15Z"/>
  </svg>`;
}
