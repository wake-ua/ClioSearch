import { computed, unref } from "vue";

const ALLOWED_TAGS = new Set([
  "a",
  "p",
  "br",
  "strong",
  "em",
  "ul",
  "ol",
  "li",
  "span",
  "code",
]);

const TAG_ATTRIBUTES = {
  a: new Set(["href", "target", "rel", "title"]),
  span: new Set(["class"]),
  p: new Set(["class"]),
  code: new Set(["class"]),
};

const SAFE_URL = /^(https?:|mailto:|tel:|\/|#)/i;

const sanitizeElement = (root) => {
  const elements = root.querySelectorAll("*");
  for (const el of elements) {
    const tag = el.tagName.toLowerCase();
    if (!ALLOWED_TAGS.has(tag)) {
      el.replaceWith(document.createTextNode(el.textContent || ""));
      continue;
    }

    for (const attr of Array.from(el.attributes)) {
      const attrName = attr.name.toLowerCase();
      const attrValue = attr.value || "";

      if (attrName.startsWith("on")) {
        el.removeAttribute(attr.name);
        continue;
      }

      const allowed = TAG_ATTRIBUTES[tag] || new Set();
      if (!allowed.has(attrName)) {
        el.removeAttribute(attr.name);
        continue;
      }

      if ((attrName === "href" || attrName === "src") && !SAFE_URL.test(attrValue)) {
        el.removeAttribute(attr.name);
      }
    }

    if (tag === "a" && el.getAttribute("target") === "_blank") {
      el.setAttribute("rel", "noopener noreferrer");
    }
  }
};

export const sanitizeHtml = (rawValue) => {
  const value = String(rawValue || "");
  if (!value) return "";
  if (typeof window === "undefined" || typeof document === "undefined") {
    return value.replace(/<[^>]*>/g, " ");
  }

  const template = document.createElement("template");
  template.innerHTML = value;
  sanitizeElement(template.content);
  return template.innerHTML;
};

export const useSafeHtml = (source) =>
  computed(() => sanitizeHtml(unref(source)));
