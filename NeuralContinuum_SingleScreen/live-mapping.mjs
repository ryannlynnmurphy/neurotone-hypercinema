// NeuroTone's calibrated EEG is already normalized; enhance movement around 0.5.
export const clamp01=x=>Math.max(0,Math.min(1,x));
export function enhance(value){return clamp01(.5+(clamp01(value)-.5)*1.65);}
export function liveVisuals(signal,architecture,field){
 return {
  rotationSpeed:.008+.30*Math.pow(enhance(signal.alpha),1.6),
  lightIntensity:.28+.72*enhance(signal.beta),
  radialField:Math.min(1,field*(.20+.85*enhance(signal.theta))),
  architecture:clamp01(architecture*(.10+1.9*enhance(signal.delta))),
 };
}
