
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const container = document.getElementById("factory3d");

container.innerHTML = "";

// =====================================
// SCENE
// =====================================

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x081321);
scene.fog = new THREE.Fog(0x081321, 45, 100);

const camera = new THREE.PerspectiveCamera(
    48,
    container.clientWidth / container.clientHeight,
    0.1,
    300
);

camera.position.set(28, 24, 32);

const renderer = new THREE.WebGLRenderer({
    antialias: true,
    powerPreference: "high-performance"
});

renderer.setSize(
    container.clientWidth,
    container.clientHeight
);

renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;

container.appendChild(renderer.domElement);

// =====================================
// CAMERA CONTROLS
// =====================================

const controls = new OrbitControls(camera, renderer.domElement);

controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.minDistance = 12;
controls.maxDistance = 65;
controls.maxPolarAngle = Math.PI / 2.05;
controls.target.set(0, 2, 0);

// =====================================
// LIGHTING
// =====================================

scene.add(new THREE.HemisphereLight(0x9bcaff, 0x192334, 2));

const mainLight = new THREE.DirectionalLight(0xffffff, 2.5);
mainLight.position.set(20, 35, 15);
mainLight.castShadow = true;
mainLight.shadow.mapSize.set(2048, 2048);
mainLight.shadow.camera.left = -35;
mainLight.shadow.camera.right = 35;
mainLight.shadow.camera.top = 35;
mainLight.shadow.camera.bottom = -35;
scene.add(mainLight);

const blueLight = new THREE.PointLight(0x168aff, 35, 35);
blueLight.position.set(-12, 8, -8);
scene.add(blueLight);

// =====================================
// MATERIALS
// =====================================

const materials = {
    floor: new THREE.MeshStandardMaterial({
        color: 0x273548,
        roughness: 0.75
    }),

    wall: new THREE.MeshStandardMaterial({
        color: 0x46586d,
        roughness: 0.8
    }),

    metal: new THREE.MeshStandardMaterial({
        color: 0x8196aa,
        metalness: 0.75,
        roughness: 0.35
    }),

    machine: new THREE.MeshStandardMaterial({
        color: 0x1766a8,
        metalness: 0.55,
        roughness: 0.35
    }),

    orange: new THREE.MeshStandardMaterial({
        color: 0xffa52b,
        metalness: 0.3,
        roughness: 0.4
    }),

    green: new THREE.MeshStandardMaterial({
        color: 0x00d69a,
        emissive: 0x003d28
    }),

    red: new THREE.MeshStandardMaterial({
        color: 0xff3555,
        emissive: 0x480014
    })
};

// =====================================
// HELPER FUNCTION
// =====================================

function addBox(
    width,
    height,
    depth,
    material,
    x,
    y,
    z,
    castShadow = true
) {
    const mesh = new THREE.Mesh(
        new THREE.BoxGeometry(width, height, depth),
        material
    );

    mesh.position.set(x, y, z);
    mesh.castShadow = castShadow;
    mesh.receiveShadow = true;

    scene.add(mesh);
    return mesh;
}

// =====================================
// FACTORY FLOOR
// =====================================

addBox(48, 0.5, 42, materials.floor, 0, -0.25, 0);

const grid = new THREE.GridHelper(48, 48, 0x3286c9, 0x35475d);
grid.position.y = 0.015;
scene.add(grid);

// =====================================
// WAREHOUSE WALLS
// =====================================

// Back wall
addBox(48, 12, 0.6, materials.wall, 0, 6, -21);

// Left wall
addBox(0.6, 12, 42, materials.wall, -24, 6, 0);

// Right wall
addBox(0.6, 12, 42, materials.wall, 24, 6, 0);

// Roof support beams
for (let x = -20; x <= 20; x += 10) {
    addBox(0.35, 0.35, 42, materials.metal, x, 11, 0);
}

// Structural pillars
for (let x = -20; x <= 20; x += 10) {
    for (let z = -17; z <= 17; z += 17) {
        addBox(0.7, 10, 0.7, materials.metal, x, 5, z);
    }
}

// =====================================
// SAFETY ZONES
// =====================================

function createZone(x, z, color, width, depth) {

    const zone = new THREE.Mesh(
        new THREE.PlaneGeometry(width, depth),
        new THREE.MeshBasicMaterial({
            color: color,
            transparent: true,
            opacity: 0.25,
            side: THREE.DoubleSide
        })
    );

    zone.rotation.x = -Math.PI / 2;
    zone.position.set(x, 0.04, z);
    scene.add(zone);

    const border = new THREE.LineSegments(
        new THREE.EdgesGeometry(
            new THREE.BoxGeometry(width, 0.08, depth)
        ),
        new THREE.LineBasicMaterial({ color: color })
    );

    border.position.set(x, 0.08, z);
    scene.add(border);
}

createZone(-13, 8, 0x168cff, 14, 10);
createZone(13, 9, 0x00e6a0, 12, 10);
createZone(13, -9, 0xff304f, 12, 10);

// =====================================
// FACTORY MACHINES
// =====================================

function createMachine(x, z) {

    addBox(4, 3, 3, materials.machine, x, 1.5, z);

    addBox(
        3.3, 0.3, 2.5,
        materials.metal,
        x, 3.15, z
    );

    addBox(
        2, 0.8, 0.15,
        materials.orange,
        x, 1.8, z + 1.6
    );

    // Machine control display
    addBox(
        0.9, 0.65, 0.12,
        materials.green,
        x, 2.4, z + 1.65
    );
}

createMachine(-14, -8);
createMachine(-14, 0);
createMachine(-14, 8);
createMachine(-5, -12);
createMachine(4, -12);

// =====================================
// INDUSTRIAL STORAGE RACKS
// =====================================

function createRack(x, z) {

    for (let y = 1; y <= 6; y += 2.5) {

        addBox(0.2, 2, 0.2, materials.orange, x - 3, y, z);
        addBox(0.2, 2, 0.2, materials.orange, x + 3, y, z);

        addBox(6, 0.2, 1.5, materials.metal, x, y, z);
    }

    // Stored boxes
    addBox(2, 1.3, 1.3, materials.machine, x - 1.5, 1.9, z);
    addBox(2, 1.3, 1.3, materials.orange, x + 1.5, 4.4, z);
}

createRack(10, -16);
createRack(18, -16);

// =====================================
// CONVEYOR BELT
// =====================================

const conveyor = new THREE.Group();

const belt = new THREE.Mesh(
    new THREE.BoxGeometry(12, 0.4, 1.8),
    new THREE.MeshStandardMaterial({ color: 0x171e28 })
);

belt.position.y = 1;
conveyor.add(belt);

for (let x = -5; x <= 5; x += 2) {

    const roller = new THREE.Mesh(
        new THREE.CylinderGeometry(0.35, 0.35, 1.7, 16),
        materials.metal
    );

    roller.rotation.x = Math.PI / 2;
    roller.position.set(x, 0.75, 0);
    conveyor.add(roller);
}

conveyor.position.set(-4, 0, 8);
scene.add(conveyor);

// =====================================
// WORKER MODELS
// =====================================

function createWorker(x, z, id) {

    const worker = new THREE.Group();

    const uniform = new THREE.MeshStandardMaterial({
        color: 0x087fbd,
        roughness: 0.5
    });

    const helmetMaterial = new THREE.MeshStandardMaterial({
        color: 0xffd02f
    });

    const body = new THREE.Mesh(
        new THREE.BoxGeometry(0.75, 1.1, 0.45),
        uniform
    );

    body.position.y = 1.35;
    worker.add(body);

    const head = new THREE.Mesh(
        new THREE.SphereGeometry(0.28, 20, 20),
        new THREE.MeshStandardMaterial({ color: 0xd9a77c })
    );

    head.position.y = 2.1;
    worker.add(head);

    const helmet = new THREE.Mesh(
        new THREE.SphereGeometry(
            0.32, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2
        ),
        helmetMaterial
    );

    helmet.position.y = 2.27;
    worker.add(helmet);

    worker.position.set(x, 0, z);
    worker.userData.id = id;

    scene.add(worker);
    return worker;
}

const workers = [
    createWorker(-3, 4, "W-001"),
    createWorker(8, 5, "W-002"),
    createWorker(17, 5, "W-003"),
    createWorker(3, -4, "W-004")
];

// =====================================
// FORKLIFT MODEL
// =====================================

const forklift = new THREE.Group();

// Main body
addForkliftPart(
    forklift,
    2.7, 1.1, 1.6,
    materials.orange,
    0, 1, 0
);

// Driver cabin
addForkliftPart(
    forklift,
    1.2, 1.7, 1.3,
    materials.metal,
    -0.35, 2.35, 0
);

// Cabin opening
addForkliftPart(
    forklift,
    0.12, 1.4, 1.35,
    materials.orange,
    0.25, 2.3, 0
);

// Forklift mast
addForkliftPart(
    forklift,
    0.2, 3, 1.5,
    materials.metal,
    1.4, 1.8, 0
);

// Forks
for (let i = 0; i < 2; i++) {

    addForkliftPart(
        forklift,
        2, 0.12, 0.16,
        materials.metal,
        2.3, 0.35, -0.45 + i * 0.9
    );
}

// Wheels
const wheelMaterial = new THREE.MeshStandardMaterial({
    color: 0x101820,
    roughness: 0.9
});

for (let x of [-0.85, 0.85]) {
    for (let z of [-0.85, 0.85]) {

        const wheel = new THREE.Mesh(
            new THREE.CylinderGeometry(0.48, 0.48, 0.3, 24),
            wheelMaterial
        );

        wheel.rotation.x = Math.PI / 2;
        wheel.position.set(x, 0.48, z);
        forklift.add(wheel);
    }
}

function addForkliftPart(
    group, width, height, depth, material, x, y, z
) {
    const part = new THREE.Mesh(
        new THREE.BoxGeometry(width, height, depth),
        material
    );

    part.position.set(x, y, z);
    part.castShadow = true;
    part.receiveShadow = true;
    group.add(part);
}

forklift.position.set(4, 0, 14);
scene.add(forklift);

// =====================================
// LABELS
// =====================================

function createLabel(text, x, y, z, color) {

    const canvas = document.createElement("canvas");
    canvas.width = 512;
    canvas.height = 128;

    const context = canvas.getContext("2d");

    context.fillStyle = "rgba(5, 15, 30, 0.85)";
    context.fillRect(0, 0, 512, 128);

    context.fillStyle = color;
    context.font = "bold 38px Arial";
    context.textAlign = "center";
    context.fillText(text, 256, 80);

    const texture = new THREE.CanvasTexture(canvas);

    const label = new THREE.Sprite(
        new THREE.SpriteMaterial({
            map: texture,
            transparent: true
        })
    );

    label.position.set(x, y, z);
    label.scale.set(5, 1.25, 1);

    scene.add(label);
}

createLabel("PRODUCTION AREA", -13, 4, 8, "#39a9ff");
createLabel("SAFE ZONE", 13, 4, 9, "#00e6a0");
createLabel("RESTRICTED ZONE", 13, 4, -9, "#ff536b");

// =====================================
// ANIMATION
// =====================================

const clock = new THREE.Clock();

function animate() {

    requestAnimationFrame(animate);

    const elapsed = clock.getElapsedTime();

    forklift.position.x = 4 + Math.sin(elapsed * 0.35) * 3;

    workers.forEach((worker, index) => {
        worker.position.y = Math.sin(elapsed * 2 + index) * 0.025;
    });

    controls.update();

    renderer.render(scene, camera);
}

animate();

// =====================================
// RESPONSIVE
// =====================================

window.addEventListener("resize", () => {

    const width = container.clientWidth;
    const height = container.clientHeight;

    if (!width || !height) return;

    camera.aspect = width / height;
    camera.updateProjectionMatrix();

    renderer.setSize(width, height);
});
