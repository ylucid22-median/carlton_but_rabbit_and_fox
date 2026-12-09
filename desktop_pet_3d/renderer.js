(function () {
  const canvas = document.getElementById('c');
  const renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  renderer.setClearColor(0x000000, 0);
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.86;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, window.innerWidth / window.innerHeight, 0.01, 200);

  // Arknights: Endfield style grounded matte lighting (no blown-out glow, cool-neutral shadows)
  scene.add(new THREE.AmbientLight(0xdce3ec, 0.36));
  scene.add(new THREE.HemisphereLight(0xf2f5fa, 0x4a5364, 0.35));
  const key = new THREE.DirectionalLight(0xfffaf2, 0.72);
  key.position.set(2.4, 4.8, 3.8);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xb8c8de, 0.28);
  fill.position.set(-3.8, 1.8, -2.6);
  scene.add(fill);

  const BULLET_TIME = 0.25;   // Arknights "bullet time": clicking an operator = 0.25x speed

  let mixer = null;
  let modelRoot = null;
  let baseDist = 1;
  let zoom = 1.0;
  let animScale = 1.0;
  let focused = false;
  let dragging = false;
  let dragMoved = false;
  let bounceTimer = 0;
  let bounceAmp = 0;
  const center = new THREE.Vector3();
  const earBones = [];

  function triggerBounce(amp) {
    bounceTimer = 0.48;
    bounceAmp = amp || 0.16;
  }

  function createOutlineMaterial(isSkinned) {
    const mat = new THREE.MeshBasicMaterial({
      color: 0x222530,
      side: THREE.BackSide,
      skinning: isSkinned,
    });
    mat.onBeforeCompile = function (shader) {
      shader.vertexShader = shader.vertexShader.replace(
        '#include <begin_vertex>',
        '#include <begin_vertex>\ntransformed += normalize(normal) * 0.015;'
      );
    };
    return mat;
  }
  const skinnedOutlineMat = createOutlineMaterial(true);
  const staticOutlineMat = createOutlineMaterial(false);

  function applyCamera() {
    camera.position.set(center.x, center.y, center.z + baseDist);
    camera.lookAt(center);
    camera.near = Math.max(0.01, baseDist * 0.01);
    camera.far = baseDist * 10;
    camera.updateProjectionMatrix();
  }

  const loader = new THREE.GLTFLoader();
  loader.load(
    'assets/carlton.glb',
    function (gltf) {
      const model = gltf.scene;
      modelRoot = model;
      scene.add(model);

      const outlineTargets = [];
      model.traverse(function (obj) {
        if (obj.isBone && obj.name.toLowerCase().indexOf('ear') !== -1) {
          earBones.push({
            bone: obj,
            side: obj.name.toLowerCase().indexOf('earl') !== -1 || obj.name.indexOf('ear.L') !== -1 ? 1 : -1,
          });
        }
        if (!obj.isMesh) return;
        const name = obj.name || '';

        // Keep GLTFLoader's MeshStandardMaterial (skinning: true already enabled!)
        // and tune to Endfield-style matte fabric with controlled low saturation
        if (obj.material) {
          obj.material.skinning = !!obj.isSkinnedMesh;
          if (obj.geometry && obj.geometry.attributes && obj.geometry.attributes.color) {
            obj.material.vertexColors = true;
          }
          if (name.indexOf('Cloak') !== -1) {
            obj.material.roughness = 0.92;
            obj.material.metalness = 0.0;
            if (obj.material.color) obj.material.color.offsetHSL(0, -0.06, -0.04);
          } else if (name.indexOf('InnerBody') !== -1) {
            obj.material.roughness = 0.88;
            obj.material.metalness = 0.0;
          } else if (name.indexOf('Eyes') !== -1) {
            obj.material.roughness = 0.55;
            obj.material.metalness = 0.0;
            if (obj.material.color) obj.material.color.offsetHSL(0, -0.10, -0.02);
          } else {
            obj.material.roughness = 0.85;
            obj.material.metalness = 0.0;
          }
          obj.material.needsUpdate = true;
        }

        if (name.indexOf('Cloak') !== -1 || name.indexOf('InnerBody') !== -1) {
          outlineTargets.push(obj);
        }
      });

      // Add subtle dark-slate outline bound to the exact same skeleton (skinning: true!)
      outlineTargets.forEach(function (obj) {
        if (!obj.parent) return;
        let outMesh;
        if (obj.isSkinnedMesh && obj.skeleton) {
          outMesh = new THREE.SkinnedMesh(obj.geometry, skinnedOutlineMat);
          outMesh.bind(obj.skeleton, obj.bindMatrix);
        } else {
          outMesh = new THREE.Mesh(obj.geometry, staticOutlineMat);
        }
        outMesh.name = obj.name + '_Outline';
        outMesh.position.copy(obj.position);
        outMesh.rotation.copy(obj.rotation);
        outMesh.scale.copy(obj.scale);
        outMesh.frustumCulled = false;
        obj.parent.add(outMesh);
      });

      const box = new THREE.Box3(
        new THREE.Vector3(-1.193, -0.211, -0.952),
        new THREE.Vector3(1.234, 1.801, 0.975)
      );
      box.getCenter(center);

      const size = box.getSize(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z);
      const fovV = (camera.fov * Math.PI) / 180;
      const fovH = 2 * Math.atan(Math.tan(fovV / 2) * camera.aspect);
      baseDist = ((maxDim / 2) / Math.tan(Math.min(fovV, fovH) / 2) + size.z / 2) * 1.10;
      applyCamera();

      if (gltf.animations && gltf.animations.length) {
        mixer = new THREE.AnimationMixer(model);
        mixer.clipAction(gltf.animations[0]).play();
        mixer.timeScale = animScale;
      }
      window.__petReady = true;
      console.log('model loaded, animations=' + gltf.animations.length +
                  ' earBones=' + earBones.length +
                  ' size=' + size.x.toFixed(2) + ',' + size.y.toFixed(2) + ',' + size.z.toFixed(2));
    },
    undefined,
    function (err) {
      console.error('load error: ' + err);
    }
  );

  const clock = new THREE.Clock();
  function animate() {
    requestAnimationFrame(animate);
    const dt = Math.min(clock.getDelta(), 0.1);
    if (mixer) mixer.update(dt);

    // Damped Q-bounce squash & stretch around center + synchronized ear jiggle
    if (modelRoot) {
      if (bounceTimer > 0) {
        bounceTimer = Math.max(0, bounceTimer - dt);
        const p = 1.0 - (bounceTimer / 0.48);
        const s = Math.sin(p * Math.PI * 3.5) * Math.exp(-4.2 * p) * bounceAmp;
        const sy = 1.0 - s;
        const sxz = 1.0 + s * 0.65;
        modelRoot.scale.set(sxz, sy, sxz);
        modelRoot.position.set(center.x * (1 - sxz), center.y * (1 - sy), center.z * (1 - sxz));

        // Extra lively plush ear flop & sway synced to the body bounce
        const earLag = Math.sin((p - 0.06) * Math.PI * 3.5) * Math.exp(-3.6 * p) * (bounceAmp / 0.16);
        for (let i = 0; i < earBones.length; i++) {
          const eb = earBones[i];
          eb.bone.rotation.x += earLag * 0.42;
          eb.bone.rotation.z += eb.side * earLag * 0.32;
          eb.bone.scale.y *= (1.0 - earLag * 0.14);
        }
      } else {
        modelRoot.scale.set(1, 1, 1);
        modelRoot.position.set(0, 0, 0);
      }
    }

    renderer.render(scene, camera);
  }
  animate();

  window.addEventListener('resize', function () {
    renderer.setSize(window.innerWidth, window.innerHeight, false);
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
  });

  window.addEventListener('focus', function () { focused = true; });
  window.addEventListener('blur', function () { focused = false; });
  focused = document.hasFocus();

  let downX = 0, downY = 0;
  canvas.addEventListener('pointerdown', function (e) {
    if (e.button !== 0) return;
    focused = true;
    dragging = true;
    dragMoved = false;
    downX = e.screenX;
    downY = e.screenY;
    try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
    window.petAPI.dragStart(e.screenX, e.screenY);
  });
  canvas.addEventListener('pointermove', function (e) {
    if (!dragging) return;
    if (Math.hypot(e.screenX - downX, e.screenY - downY) > 4) {
      dragMoved = true;
    }
    window.petAPI.dragMove(e.screenX, e.screenY);
  });
  canvas.addEventListener('pointerup', function (e) {
    if (!dragging) return;
    dragging = false;
    window.petAPI.dragEnd();
    triggerBounce(dragMoved ? 0.10 : 0.15);
  });

  // wheel zoom: resize the entire window around its center so enlarged Carlton is never clipped
  canvas.addEventListener('wheel', function (e) {
    e.preventDefault();
    if (!focused) return;
    const factor = e.deltaY < 0 ? 1.12 : (1 / 1.12);
    zoom = Math.min(4.5, Math.max(0.45, zoom * factor));
    window.petAPI.setScale(zoom);
  }, { passive: false });

  // double click: toggle Arknights bullet-time (0.25x) slow motion
  canvas.addEventListener('dblclick', function (e) {
    e.preventDefault();
    animScale = (animScale === 1.0) ? BULLET_TIME : 1.0;
    if (mixer) mixer.timeScale = animScale;
    triggerBounce(0.16);
    console.log('animScale=' + animScale);
  });

  const menu = document.getElementById('menu');
  const mSlow = document.getElementById('m-slow');
  const mReset = document.getElementById('m-reset');
  const mQuit = document.getElementById('m-quit');

  function hideMenu() {
    if (menu) menu.style.display = 'none';
  }

  canvas.addEventListener('pointerdown', function () { hideMenu(); });

  canvas.addEventListener('contextmenu', function (e) {
    e.preventDefault();
    if (!menu) return;
    mSlow.textContent = (animScale === 1.0) ? '切换 0.25× 慢放' : '恢复 1.0× 常速';
    menu.style.display = 'block';
    const mw = menu.offsetWidth || 110;
    const mh = menu.offsetHeight || 86;
    const left = Math.min(e.clientX, Math.max(4, window.innerWidth - mw - 4));
    const top = Math.min(e.clientY, Math.max(4, window.innerHeight - mh - 4));
    menu.style.left = left + 'px';
    menu.style.top = top + 'px';
  });

  if (mSlow) {
    mSlow.addEventListener('click', function () {
      hideMenu();
      animScale = (animScale === 1.0) ? BULLET_TIME : 1.0;
      if (mixer) mixer.timeScale = animScale;
      triggerBounce(0.16);
    });
  }
  if (mReset) {
    mReset.addEventListener('click', function () {
      hideMenu();
      zoom = 1.0;
      window.petAPI.setScale(1.0);
    });
  }
  if (mQuit) {
    mQuit.addEventListener('click', function () {
      hideMenu();
      window.petAPI.quit();
    });
  }

  document.getElementById('close').addEventListener('click', function () {
    window.petAPI.quit();
  });

  window.__petState = {
    get zoom() { return zoom; },
    get animScale() { return animScale; },
    get focused() { return focused; },
  };

  window.__petProbe = function (t) {
    const out = {};
    if (!mixer) return out;
    out.camera = [+camera.position.x.toFixed(3), +camera.position.y.toFixed(3), +camera.position.z.toFixed(3)];
    mixer.setTime(t);
    scene.updateMatrixWorld(true);
    ["spin_1", "spin_2"].forEach(function (name) {
      const o = scene.getObjectByName(name);
      if (o) {
        const p = new THREE.Vector3();
        o.getWorldPosition(p);
        out[name] = [+p.x.toFixed(3), +p.y.toFixed(3), +p.z.toFixed(3)];
      }
    });
    return out;
  };
})();
