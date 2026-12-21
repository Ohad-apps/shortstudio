// Polyfork loader with timeout + procedural fallback. Only used with `polyfork` label.
// Usage: const obj = await loadPolyfork(THREE, 'asset-id', () => fallbackMesh());
window.__polyforkStatus = { requested: [], loaded: [], failed: [] };
// NOTE: /cdn/<id>.glb URL pattern is UNVERIFIED until confirmed via Polyfork MCP.
export async function loadPolyfork(THREE, assetId, makeFallback, timeoutMs = 8000) {
  window.__polyforkStatus.requested.push(assetId);
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    const res = await fetch(`https://polyfork.dev/cdn/${assetId}.glb`, { signal: ctrl.signal });
    clearTimeout(timer);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const buf = await res.arrayBuffer();
    const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
    const gltf = await new GLTFLoader().parseAsync(buf, '');
    window.__polyforkStatus.loaded.push(assetId);
    return gltf.scene;
  } catch (e) {
    window.__polyforkStatus.failed.push(assetId + ': ' + e.message);
    return makeFallback ? makeFallback() : new THREE.Group();
  }
}
