const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.resolve(__dirname, "../..");
const visibilitySource = fs.readFileSync(path.join(root, "website/static/js/password-visibility.js"), "utf8");

class FakeElement {
  constructor(tagName = "div") {
    this.tagName = tagName.toUpperCase();
    this.nodeType = 1;
    this.attributes = new Map();
    this.children = [];
    this.listeners = new Map();
    this.dataset = {};
    this.classList = {
      add: value => this.className = `${this.className || ""} ${value}`.trim(),
    };
  }
  append(...items) {
    for (const item of items) {
      item.parentNode = this;
      item.parentElement = this;
      this.children.push(item);
    }
  }
  insertBefore(item, reference) {
    const index = this.children.indexOf(reference);
    if (index < 0) throw new Error("Reference child not found");
    const oldParent = reference.parentNode;
    if (oldParent) oldParent.children = oldParent.children.filter(child => child !== reference);
    item.parentNode = this;
    item.parentElement = this;
    reference.parentNode = item;
    reference.parentElement = item;
    item.children.push(reference);
    this.children.splice(index, 0, item);
  }
  replaceChildren(...items) { this.children = items; }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.get(name) ?? null; }
  addEventListener(name, callback) {
    const listeners = this.listeners.get(name) || [];
    listeners.push(callback);
    this.listeners.set(name, listeners);
  }
  dispatch(name) { for (const callback of this.listeners.get(name) || []) callback({ target: this }); }
  querySelector(selector) {
    return this.children.find(child => selector === "svg" && child.tagName === "SVG") || null;
  }
  querySelectorAll(selector) {
    if (selector !== 'input[type="password"]') return [];
    return this.children.flatMap(child => child instanceof FakeInput ? [child] : child.querySelectorAll(selector));
  }
  matches(selector) { return selector === 'input[type="password"]' && this instanceof FakeInput && this.type === "password"; }
}

class FakeInput extends FakeElement {
  constructor(id, type = "password") { super("input"); this.id = id; this.type = type; this.focusCount = 0; }
  closest(selector) { return selector === ".password-wrap" ? this.parentElement || null : null; }
  focus() { this.focusCount++; }
}

class FakeDocument extends FakeElement {
  constructor(inputs, buttons) {
    super("html");
    this.documentElement = this;
    this.buttons = new Map();
    this.inputs = new Map(inputs.map(input => [input.id, input]));
    for (const input of inputs) {
      const button = buttons.find(candidate => candidate.dataset.toggle === input.id);
      if (button) {
        const wrapper = new FakeElement("span");
        wrapper.className = "password-wrap";
        wrapper.append(input, button);
        input.parentElement = wrapper;
        button.parentElement = wrapper;
        this.append(wrapper);
        this.buttons.set(input.id, button);
      } else this.append(input);
    }
  }
  querySelector(selector) {
    const match = selector.match(/^\.password-toggle\[data-toggle="([^"]+)"\]$/);
    return match ? this.buttons.get(match[1]) || null : null;
  }
  createElement(tagName) { return new FakeElement(tagName); }
  createElementNS(_namespace, tagName) { return new FakeElement(tagName); }
  addInput(input) { this.inputs.set(input.id, input); this.append(input); }
}

function runVisibilityScript(inputs, buttons) {
  let mutationCallback = null;
  const document = new FakeDocument(inputs, buttons);
  const context = vm.createContext({
    document,
    HTMLInputElement: FakeInput,
    Node: { ELEMENT_NODE: 1 },
    CSS: { escape: value => value },
    MutationObserver: class {
      constructor(callback) { mutationCallback = callback; }
      observe() {}
    },
  });
  vm.runInContext(visibilitySource, context);
  return { document, mutationCallback };
}

function toggleButton(id) {
  const button = new FakeElement("button");
  button.dataset.toggle = id;
  button.className = "password-toggle";
  return button;
}

test("login password toggles once and updates its accessible state", () => {
  const input = new FakeInput("password");
  const button = toggleButton("password");
  const { document } = runVisibilityScript([input], [button]);
  button.dispatch("click");
  assert.equal(input.type, "text");
  assert.equal(button.getAttribute("aria-label"), "Скрыть пароль");
  assert.equal(button.getAttribute("aria-pressed"), "true");
  assert.equal(button.querySelector("svg") !== null, true);

  // A second script evaluation must not bind another click handler to the same input.
  vm.runInNewContext(visibilitySource, {
    document, HTMLInputElement: FakeInput, Node: { ELEMENT_NODE: 1 }, CSS: { escape: value => value },
    MutationObserver: class { constructor() {} observe() {} },
  });
  button.dispatch("click");
  assert.equal(input.type, "password");
  assert.equal(button.getAttribute("aria-label"), "Показать пароль");
  assert.equal(button.getAttribute("aria-pressed"), "false");
  assert.equal(button.listeners.get("click").length, 1);
});

test("registration password and confirmation toggle independently", () => {
  const password = new FakeInput("reg-password");
  const confirmation = new FakeInput("reg-confirm");
  const passwordButton = toggleButton(password.id);
  const confirmationButton = toggleButton(confirmation.id);
  runVisibilityScript([password, confirmation], [passwordButton, confirmationButton]);

  passwordButton.dispatch("click");
  assert.equal(password.type, "text");
  assert.equal(confirmation.type, "password");
  confirmationButton.dispatch("click");
  assert.equal(password.type, "text");
  assert.equal(confirmation.type, "text");
  passwordButton.dispatch("click");
  assert.equal(password.type, "password");
  assert.equal(confirmation.type, "text");
});

test("dynamically added fields are attached when their type becomes password", () => {
  const { document, mutationCallback } = runVisibilityScript([], []);
  const input = new FakeInput("dynamic-password", "text");
  document.addInput(input);
  input.type = "password";
  mutationCallback([{ type: "attributes", target: input, attributeName: "type" }]);
  const button = input.parentElement.children.find(child => child.tagName === "BUTTON");
  assert.ok(button);
  button.dispatch("click");
  assert.equal(input.type, "text");
  assert.equal(button.getAttribute("aria-label"), "Скрыть пароль");
});

test("login and registration both load the shared script and have matching password selectors", () => {
  const login = fs.readFileSync(path.join(root, "website/login.html"), "utf8");
  const registration = fs.readFileSync(path.join(root, "website/register.html"), "utf8");
  const appScript = fs.readFileSync(path.join(root, "website/static/js/app.js"), "utf8");
  for (const html of [login, registration]) assert.match(html, /\/static\/js\/password-visibility\.js/);
  assert.match(login, /id="password" type="password"/);
  assert.match(login, /data-toggle="password"/);
  assert.match(registration, /id="reg-password" name="password" type="password"/);
  assert.match(registration, /data-toggle="reg-password"/);
  assert.match(registration, /id="reg-confirm" name="confirm" type="password"/);
  assert.doesNotMatch(appScript, /querySelectorAll\(["']\[data-toggle\]["']\)/);
});
