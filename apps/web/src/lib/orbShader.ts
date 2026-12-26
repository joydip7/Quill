/** Draws the orb: a ball of molten sealing wax. Returns a function that paints one frame. */

const VERTEX = "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}"

const FRAGMENT = `
precision highp float;
uniform vec2 size;
uniform float time, level, flow;

float hash(vec3 p) {
  p = fract(p * .3183099 + .1);
  p *= 17.;
  return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3. - 2. * f);
  return mix(
    mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
    mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y),
    f.z);
}
float clouds(vec3 p) {
  return noise(p) * .53 + noise(p * 2.1) * .3 + noise(p * 4.3) * .17;
}
void main() {
  vec2 p = (gl_FragCoord.xy * 2. - size) / size.y;
  float d = length(p);
  vec2 way = p / max(d, .001);
  float wave = noise(vec3(way * 1.7, time * 1.6)) - .5;
  float R = .58 + level * (.05 + wave * .13);

  vec3 pink = vec3(1., .52, .6), butter = vec3(1., .8, .46), peach = vec3(1., .6, .42);
  vec3 side = mix(pink, butter, smoothstep(-.5, .5, p.x));

  float out_ = max(d - R, 0.);
  float glow = exp(-out_ * 7.) * (.26 + level * .5) * smoothstep(1., .7, d);
  vec3 color = mix(peach, side, .5) * glow;
  float alpha = glow;

  if (d < R) {
    float z = sqrt(max(1. - d * d / (R * R), 0.));
    vec3 n = vec3(p / R, z);
    vec3 q = n * 1.25 + vec3(0., 0., time * .16);
    float swirl = clouds(q * 1.5 + vec3(time * .13, -time * .1, 0.));
    float f = clouds(q * 1.2 + swirl * (1.6 + flow));
    float light = dot(n, normalize(vec3(-.5, .62, .6))) + (f - .5) * 1.15;
    vec3 ball = mix(vec3(.36, .02, .1), vec3(.88, .17, .19), smoothstep(-.55, .1, light));
    ball = mix(ball, peach, smoothstep(0., .62, light));
    ball = mix(ball, vec3(1., .94, .8), smoothstep(.55, 1.15, light));
    ball += side * pow(1. - z, 2.6) * (.55 + level * .6);
    float edge = smoothstep(0., .015, R - d);
    color = mix(color, ball, edge);
    alpha = mix(alpha, 1., edge);
  }
  gl_FragColor = vec4(color, alpha);
}`

export type OrbFrame = (time: number, level: number, flow: number) => void

/** Null when this browser has no WebGL, so a plain ball can be shown instead. */
export function createOrb(canvas: HTMLCanvasElement): OrbFrame | null {
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false })
  const program = gl?.createProgram()
  if (!gl || !program) return null
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type)
    if (!shader) return null
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null
  gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  const corner = gl.getAttribLocation(program, "a")
  gl.enableVertexAttribArray(corner)
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0)
  const at = (name: string) => gl.getUniformLocation(program, name)
  const [size, time, level, flow] = ["size", "time", "level", "flow"].map(at)

  return (now, loud, speed) => {
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform2f(size, canvas.width, canvas.height)
    gl.uniform1f(time, now)
    gl.uniform1f(level, loud)
    gl.uniform1f(flow, speed)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
}
