import { useEffect, useRef, useState } from "react";
import { Extension } from "@tiptap/core";
import { useEditor, EditorContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Underline from "@tiptap/extension-underline";
import { TextStyle, FontFamily } from "@tiptap/extension-text-style";
import Image from "@tiptap/extension-image";
import TextAlign from "@tiptap/extension-text-align";

const FONT_OPTIONS = [
  { label: "Font: Default", value: "" },
  { label: "Sans", value: "Arial, Helvetica, sans-serif" },
  { label: "Serif", value: "Georgia, Times New Roman, serif" },
  { label: "Mono", value: "Courier New, monospace" },
];

const LINE_SPACING_OPTIONS = [
  { label: "Spacing: Default", value: "" },
  { label: "Spacing: 1.0", value: "1.0" },
  { label: "Spacing: 1.5", value: "1.5" },
  { label: "Spacing: 2.0", value: "2.0" },
];

const ORDERED_STYLE_OPTIONS = [
  { label: "1, 2, 3", value: "decimal" },
  { label: "i, ii, iii", value: "lowerRoman" },
  { label: "I, II, III", value: "upperRoman" },
  { label: "a, b, c", value: "lowerLetter" },
  { label: "A, B, C", value: "upperLetter" },
];

const BULLET_STYLE_OPTIONS = [
  { label: "Disc", value: "disc" },
  { label: "Circle", value: "circle" },
  { label: "Square", value: "square" },
];

const CSS_ORDERED_MAP = {
  decimal: "decimal",
  lowerRoman: "lower-roman",
  upperRoman: "upper-roman",
  lowerLetter: "lower-alpha",
  upperLetter: "upper-alpha",
};

const MAX_IMAGE_BYTES = 2 * 1024 * 1024; // 2 MB
const ALLOWED_IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif"];
const ALLOWED_IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".gif"];

const LineHeight = Extension.create({
  name: "lineHeight",

  addOptions() {
    return {
      types: ["paragraph", "heading"],
    };
  },

  addGlobalAttributes() {
    return [
      {
        types: this.options.types,
        attributes: {
          lineHeight: {
            default: null,
            parseHTML: (element) => element.style.lineHeight || null,
            renderHTML: (attributes) => {
              if (!attributes.lineHeight) {
                return {};
              }
              return { style: `line-height: ${attributes.lineHeight}` };
            },
          },
        },
      },
    ];
  },

  addCommands() {
    return {
      setLineHeight:
        (lineHeight) =>
        ({ commands }) => {
          return this.options.types
            .map((type) => commands.updateAttributes(type, { lineHeight }))
            .some(Boolean);
        },
      unsetLineHeight:
        () =>
        ({ commands }) => {
          return this.options.types
            .map((type) => commands.resetAttributes(type, "lineHeight"))
            .some(Boolean);
        },
    };
  },
});

const ListStyleExtension = Extension.create({
  name: "listStyleExtension",

  addGlobalAttributes() {
    return [
      {
        types: ["orderedList"],
        attributes: {
          listStyle: {
            default: "decimal",
            parseHTML: (element) =>
              element.getAttribute("data-list-style") ||
              element.style.listStyleType ||
              "decimal",
            renderHTML: (attributes) => {
              const cssType = CSS_ORDERED_MAP[attributes.listStyle] || "decimal";
              return {
                style: `list-style-type: ${cssType}`,
                "data-list-style": attributes.listStyle || "decimal",
              };
            },
          },
        },
      },
      {
        types: ["bulletList"],
        attributes: {
          bulletStyle: {
            default: null,
            parseHTML: (element) =>
              element.getAttribute("data-bullet-style") ||
              element.style.listStyleType ||
              null,
            renderHTML: (attributes) => {
              if (!attributes.bulletStyle) {
                return {};
              }
              return {
                style: `list-style-type: ${attributes.bulletStyle}`,
                "data-bullet-style": attributes.bulletStyle,
              };
            },
          },
        },
      },
    ];
  },
});

export default function Editor({ content, onChange, readOnly = false }) {
  const imageInputRef = useRef(null);
  const [imageError, setImageError] = useState(null);

  const editor = useEditor({
    extensions: [
      StarterKit,
      Underline,
      TextStyle,
      FontFamily,
      Image,
      TextAlign.configure({ types: ["heading", "paragraph"] }),
      LineHeight,
      ListStyleExtension,
    ],
    content: content || { type: "doc", content: [] },
    editable: !readOnly,
    onUpdate: ({ editor: ed }) => {
      if (!readOnly && onChange) {
        onChange(ed.getJSON());
      }
    },
  });

  useEffect(() => {
    if (editor) {
      editor.setEditable(!readOnly);
    }
  }, [editor, readOnly]);

  if (!editor) {
    return null;
  }

  const currentFont = editor.getAttributes("textStyle").fontFamily || "";
  const currentLineHeight =
    editor.getAttributes("paragraph").lineHeight ||
    editor.getAttributes("heading").lineHeight ||
    "";
  const currentOrderedStyle = editor.getAttributes("orderedList").listStyle || "decimal";
  const currentBulletStyle = editor.getAttributes("bulletList").bulletStyle || "disc";

  const handleFontChange = (e) => {
    const value = e.target.value;
    if (!value) {
      editor.chain().focus().unsetFontFamily().run();
    } else {
      editor.chain().focus().setFontFamily(value).run();
    }
  };

  const handleLineSpacingChange = (e) => {
    const value = e.target.value;
    if (!value) {
      editor.chain().focus().unsetLineHeight().run();
    } else {
      editor.chain().focus().setLineHeight(value).run();
    }
  };

  const handleOrderedStyleChange = (e) => {
    const listStyle = e.target.value;
    if (editor.isActive("orderedList")) {
      editor.chain().focus().updateAttributes("orderedList", { listStyle }).run();
    } else {
      editor.chain().focus().toggleOrderedList().updateAttributes("orderedList", { listStyle }).run();
    }
  };

  const handleBulletStyleChange = (e) => {
    const bulletStyle = e.target.value;
    if (editor.isActive("bulletList")) {
      editor.chain().focus().updateAttributes("bulletList", { bulletStyle }).run();
    } else {
      editor.chain().focus().toggleBulletList().updateAttributes("bulletList", { bulletStyle }).run();
    }
  };

  const handleImageSelect = (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    setImageError(null);
    if (!file) return;

    const lowerName = file.name.toLowerCase();
    const hasValidExt = ALLOWED_IMAGE_EXTS.some((ext) => lowerName.endsWith(ext));
    if (!ALLOWED_IMAGE_TYPES.includes(file.type) && !hasValidExt) {
      setImageError("Unsupported image type. Please choose a .png, .jpg, .jpeg, or .gif file.");
      return;
    }

    if (file.size > MAX_IMAGE_BYTES) {
      setImageError("Image is too large. Maximum allowed size is 2 MB.");
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        editor.chain().focus().setImage({ src: reader.result }).run();
      }
    };
    reader.onerror = () => {
      setImageError("Failed to read the selected image file.");
    };
    reader.readAsDataURL(file);
  };

  return (
    <div className={`editor-wrapper ${readOnly ? "editor-readonly" : ""}`}>
      {!readOnly && (
        <>
          <div className="editor-toolbar" role="toolbar" aria-label="Formatting options">
            <select
              className="toolbar-select"
              value={currentFont}
              onChange={handleFontChange}
              aria-label="Font family"
              title="Font family"
            >
              {FONT_OPTIONS.map((opt) => (
                <option key={opt.label} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <select
              className="toolbar-select"
              value={currentLineHeight}
              onChange={handleLineSpacingChange}
              aria-label="Line spacing"
              title="Line spacing"
            >
              {LINE_SPACING_OPTIONS.map((opt) => (
                <option key={opt.label} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <span className="toolbar-divider" />

            <button
              type="button"
              onClick={() => editor.chain().focus().toggleBold().run()}
              className={editor.isActive("bold") ? "is-active" : ""}
              title="Bold"
            >
              <strong>B</strong>
            </button>
            <button
              type="button"
              onClick={() => editor.chain().focus().toggleItalic().run()}
              className={editor.isActive("italic") ? "is-active" : ""}
              title="Italic"
            >
              <em>I</em>
            </button>
            <button
              type="button"
              onClick={() => editor.chain().focus().toggleUnderline().run()}
              className={editor.isActive("underline") ? "is-active" : ""}
              title="Underline"
            >
              <u>U</u>
            </button>

            <span className="toolbar-divider" />

            {[1, 2, 3].map((level) => (
              <button
                key={level}
                type="button"
                onClick={() => editor.chain().focus().toggleHeading({ level }).run()}
                className={editor.isActive("heading", { level }) ? "is-active" : ""}
                title={`Heading ${level}`}
              >
                H{level}
              </button>
            ))}

            <span className="toolbar-divider" />

            <button
              type="button"
              onClick={() => editor.chain().focus().setTextAlign("left").run()}
              className={editor.isActive({ textAlign: "left" }) ? "is-active" : ""}
              title="Align Left"
            >
              Left
            </button>
            <button
              type="button"
              onClick={() => editor.chain().focus().setTextAlign("center").run()}
              className={editor.isActive({ textAlign: "center" }) ? "is-active" : ""}
              title="Align Center"
            >
              Center
            </button>
            <button
              type="button"
              onClick={() => editor.chain().focus().setTextAlign("right").run()}
              className={editor.isActive({ textAlign: "right" }) ? "is-active" : ""}
              title="Align Right"
            >
              Right
            </button>
            <button
              type="button"
              onClick={() => editor.chain().focus().setTextAlign("justify").run()}
              className={editor.isActive({ textAlign: "justify" }) ? "is-active" : ""}
              title="Justify"
            >
              Justify
            </button>

            <span className="toolbar-divider" />

            <button
              type="button"
              onClick={() => editor.chain().focus().toggleBulletList().run()}
              className={editor.isActive("bulletList") ? "is-active" : ""}
              title="Bullet List"
            >
              Bullets
            </button>
            <select
              className="toolbar-select"
              value={currentBulletStyle}
              onChange={handleBulletStyleChange}
              aria-label="Bullet list style"
              title="Bullet list style"
            >
              {BULLET_STYLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => editor.chain().focus().toggleOrderedList().run()}
              className={editor.isActive("orderedList") ? "is-active" : ""}
              title="Numbered List"
            >
              Numbered
            </button>
            <select
              className="toolbar-select"
              value={currentOrderedStyle}
              onChange={handleOrderedStyleChange}
              aria-label="Numbered list style"
              title="Numbered list style"
            >
              {ORDERED_STYLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <span className="toolbar-divider" />

            <input
              ref={imageInputRef}
              type="file"
              accept=".png,.jpg,.jpeg,.gif,image/png,image/jpeg,image/gif"
              onChange={handleImageSelect}
              style={{ display: "none" }}
            />
            <button
              type="button"
              onClick={() => imageInputRef.current?.click()}
              title="Insert Image (max 2 MB)"
            >
              Image
            </button>
          </div>
          {imageError && <div className="toolbar-error">{imageError}</div>}
        </>
      )}

      <EditorContent editor={editor} className="editor-content" />
    </div>
  );
}
