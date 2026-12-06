import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, PresentationFile } from "@oai/artifact-tool";

const ROOT = "C:/Users/Collins/Python/FTEC5660/FTEC5660-group_project";
const DIR = `${ROOT}/poster/poster_zzw/1`;
const WORK = `${DIR}/.work`;
const SOURCE = `${DIR}/template 1.pptx`;
const DRAFT = `${WORK}/researchfit-poster-A0-artifact-draft.pptx`;
const PREVIEW = `${WORK}/researchfit-poster-A0-artifact-preview.png`;

const FONT = "Calibri";
const C = {
  navy: "#053059",
  dark: "#071F35",
  deep: "#0A3A56",
  cyan: "#57DAED",
  cyanPale: "#D1F4F8",
  amber: "#FFC05B",
  amberPale: "#FFEECC",
  purple: "#C3AEFF",
  purplePale: "#EDE6FF",
  white: "#FFFFFF",
  ink: "#1C2935",
  muted: "#596773",
};
const IN = 96;
const px = (inches) => inches * IN;

const presentation = await PresentationFile.importPptx(await FileBlob.load(SOURCE));
const templateSlide = presentation.slides.getItem(0);
const layoutId = templateSlide.layout.id;
templateSlide.delete();
const slide = presentation.slides.add({ layoutId });
slide.frame = {
  left: 0,
  top: 0,
  width: (841 / 25.4) * IN,
  height: (1189 / 25.4) * IN,
};

const layout = presentation.layouts.items.find((item) => item.name === "Title Slide");
if (!layout) throw new Error("Expected the template's Title Slide layout.");

// The template has a full-width section band at the top of its body. The dark
// architecture field below replaces that band, so suppress the old strip.
const bodyBand = layout.shapes.items.find((shape) => shape.name === "Rectangle 21");
if (bodyBand) {
  bodyBand.hidden = true;
  bodyBand.position = { left: 0, top: 0, width: 0, height: 0 };
}

const footerRule = layout.shapes.items.find((shape) => shape.name === "Straight Connector 31");
if (footerRule) {
  footerRule.position = { left: 72, top: 4372, width: 3034, height: 0 };
  footerRule.line = { style: "solid", fill: C.navy, width: 2 };
}
const footer = layout.shapes.items.find((shape) => shape.name === "TextBox 32");
if (footer) {
  footer.position = { left: 595, top: 4400, width: 1988, height: 56 };
  footer.text = "FTEC5660 Group Project     ResearchFit";
  footer.text.style = {
    typeface: FONT,
    fontSize: "20pt",
    bold: true,
    color: C.ink,
    alignment: "center",
    verticalAlignment: "middle",
  };
}

function rect(name, x, y, w, h, fill, radius = 0) {
  return slide.shapes.add({
    geometry: radius ? "roundRect" : "rect",
    name,
    position: { left: px(x), top: px(y), width: px(w), height: px(h) },
    fill,
    line: { style: "solid", fill: "none", width: 0 },
    ...(radius ? { borderRadius: px(radius) } : {}),
  });
}

function addText(name, x, y, w, h, value, {
  size = 22,
  color = C.ink,
  bold = false,
  italic = false,
  align = "left",
  valign = "middle",
} = {}) {
  const shape = slide.shapes.add({
    geometry: "textbox",
    name,
    position: { left: px(x), top: px(y), width: px(w), height: px(h) },
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  shape.text = value;
  shape.text.insets = 0;
  shape.text.style = {
    typeface: FONT,
    fontSize: `${size}pt`,
    color,
    bold,
    italic,
    alignment: align,
    verticalAlignment: valign,
  };
  return shape;
}

function addShape(name, geometry, x, y, w, h, fill, stroke, strokeWidth = 4) {
  return slide.shapes.add({
    geometry,
    name,
    position: { left: px(x), top: px(y), width: px(w), height: px(h) },
    fill,
    line: { style: "solid", fill: stroke, width: strokeWidth },
  });
}

function node(name, geometry, x, y, w, h, title, detail, {
  stroke = C.cyan,
  fill = C.deep,
  dark = true,
  titleSize = 27,
  detailSize = 19,
} = {}) {
  const body = addShape(`${name}-shape`, geometry, x, y, w, h, fill, stroke, 4);
  const textColor = dark ? C.white : C.navy;
  addText(`${name}-title`, x + 0.12, y + h * 0.23, w - 0.24, h * 0.30,
    title, { size: titleSize, color: textColor, bold: true, align: "center" });
  if (detail) {
    addText(`${name}-detail`, x + 0.12, y + h * 0.57, w - 0.24, h * 0.27,
      detail, { size: detailSize, color: textColor, align: "center" });
  }
  return body;
}

function arrow(name, from, to, color, fromSide = "right", toSide = "left", width = 4) {
  return slide.shapes.connect(from, to, {
    kind: "straight",
    fromSide,
    toSide,
    line: { style: "solid", fill: color, width },
    tail: { type: "triangle", width: "med", length: "med" },
  });
}

function sectionHeading(x, y, number, title, width) {
  addText(`section-${number}-heading`, x, y, width, 0.66,
    `${number}  ${title}`, { size: 31, color: C.navy, bold: true });
  slide.shapes.add({
    geometry: "line",
    name: `section-${number}-rule`,
    position: { left: px(x), top: px(y + 0.76), width: px(width), height: 0 },
    fill: "none",
    line: { style: "solid", fill: C.cyan, width: 4 },
  });
}

// Template title banner, crest, and brand colors remain inherited and editable.
addText("poster-title", 7.15, 0.55, 25.10, 2.70,
  "ResearchFit: Matching Logic\nand Application Architecture",
  { size: 66, color: C.white, bold: true, align: "center" });
addText("poster-subtitle", 7.20, 3.46, 25.00, 0.72,
  "Student-controlled CV review, local ranking, and evidence-backed email drafts",
  { size: 28, color: C.white, align: "center" });
addText("poster-course-date", 7.20, 4.22, 25.00, 0.50,
  "FTEC5660 Group Project, December 2026",
  { size: 22, color: C.white, align: "center" });

// Architecture uses one soft-corner dark field and varied editable shapes.
rect("architecture-background", 0.55, 6.82, 32.00, 14.72, C.dark, 0.28);
addText("architecture-heading", 1.15, 7.18, 22.70, 0.73,
  "01  APPLICATION ARCHITECTURE", { size: 34, color: C.white, bold: true });
addText("architecture-subtitle", 1.15, 8.02, 25.10, 0.55,
  "Student evidence and faculty text meet in a local, source-linked ranking flow",
  { size: 22, color: C.cyanPale });

for (const [x, color, label] of [
  [25.35, C.cyan, "Student"],
  [27.82, C.amber, "Faculty"],
  [30.20, C.purple, "AI"],
]) {
  addShape(`legend-${label.toLowerCase()}-dot`, "ellipse", x, 7.63, 0.18, 0.18, color, color, 1);
  addText(`legend-${label.toLowerCase()}-label`, x + 0.27, 7.49, 1.60, 0.42,
    label, { size: 17, color: C.white });
}

addText("web-client-label", 1.75, 9.20, 6.40, 0.44,
  "BROWSER   studio.js + gateway.js", { size: 19, color: C.cyan, bold: true });
addText("api-label", 10.65, 9.20, 10.40, 0.44,
  "FASTAPI   student, match, and draft routes", { size: 19, color: C.white, bold: true });

const student = node("architecture-student", "ellipse", 1.75, 10.48, 2.85, 2.85,
  "Student", "CV + questionnaire", { stroke: C.cyan, titleSize: 26, detailSize: 17 });
const extract = node("architecture-extract", "diamond", 7.05, 10.50, 2.87, 2.87,
  "DeepSeek", "extract JSON", { stroke: C.purple, titleSize: 22, detailSize: 17 });
const session = node("architecture-session", "can", 12.30, 10.50, 2.85, 2.87,
  "Session", "30 min idle", { stroke: C.cyan, titleSize: 25, detailSize: 18 });
const facultySource = node("architecture-faculty-source", "can", 1.75, 14.94, 2.85, 2.85,
  "Faculty TXT", "27 local files", { stroke: C.amber, titleSize: 24, detailSize: 18 });
const parseFaculty = node("architecture-faculty-parse", "ellipse", 7.05, 14.94, 2.87, 2.85,
  "Read + parse", "cap at 6 chunks", { stroke: C.amber, titleSize: 23, detailSize: 17 });
const facultyChunks = node("architecture-faculty-chunks", "hexagon", 12.30, 14.94, 2.85, 2.85,
  "Research", "chunks", { stroke: C.amber, titleSize: 23, detailSize: 18 });
const rank = node("architecture-local-rank", "ellipse", 19.05, 12.10, 3.82, 3.82,
  "Local ranking", "double max", { stroke: C.cyan, titleSize: 26, detailSize: 20 });
const results = node("architecture-results", "hexagon", 25.25, 12.10, 5.75, 3.75,
  "Rank + evidence", "source-linked results", { stroke: C.purple, titleSize: 26, detailSize: 19 });
const polish = node("architecture-polish", "diamond", 26.73, 16.62, 2.80, 2.80,
  "Optional", "AI polish / translation", { stroke: C.purple, titleSize: 20, detailSize: 16 });

arrow("student-to-extract", student, extract, C.cyan);
arrow("extract-to-session", extract, session, C.cyan);
arrow("faculty-to-reader", facultySource, parseFaculty, C.amber);
arrow("reader-to-chunks", parseFaculty, facultyChunks, C.amber);
arrow("session-to-rank", session, rank, C.cyan);
arrow("chunks-to-rank", facultyChunks, rank, C.amber);
arrow("rank-to-results", rank, results, C.cyan);
arrow("results-to-polish", results, polish, C.purple, "bottom", "top");
addText("architecture-implementation-note", 1.20, 19.04, 29.65, 0.92,
  "The API reads faculty TXT files at request time. No runtime crawler or persistent faculty/vector database. DeepSeek handles text tasks, while local vectors rank supervisors.",
  { size: 18, color: C.white, bold: true });

sectionHeading(0.70, 22.20, "02", "STUDENT-TO-DRAFT WORKFLOW", 15.45);
addText("workflow-summary", 0.72, 23.15, 15.25, 0.70,
  "Consent and review gates stay under student control",
  { size: 21, color: C.muted });
slide.shapes.add({
  geometry: "line",
  name: "workflow-timeline",
  position: { left: px(2.02), top: px(25.00), width: 0, height: px(17.42) },
  fill: "none",
  line: { style: "solid", fill: C.cyan, width: 6 },
});

const steps = [
  [25.00, "Upload CV", "PDF, DOCX, or TXT. Give consent before DeepSeek extraction."],
  [27.63, "Extract and check facts", "DeepSeek returns JSON. The API checks each quote and source location."],
  [30.26, "Review and confirm", "Edit facts, select experiences, and choose PhD, MPhil, or RA."],
  [32.89, "Choose a matching path", "Pick research questions, explore a new field, or use experience only."],
  [35.52, "Match and inspect evidence", "The API checks the session and candidate gate, then ranks local vectors."],
  [38.15, "Recheck sources and draft", "The API rematches and prepares English and Chinese base drafts with claims."],
  [40.78, "Review and send", "Polish or translate if wanted. The student sends; idle sessions expire after 30 min."],
];
for (const [index, [y, title, detail]] of steps.entries()) {
  const number = index + 1;
  addShape(`workflow-step-${number}-circle`, "ellipse", 1.46, y, 1.12, 1.12,
    number % 3 === 1 ? C.navy : C.cyan, C.white, 3);
  addText(`workflow-step-${number}-number`, 1.47, y + 0.04, 1.10, 1.02,
    String(number), { size: 27, color: number % 3 === 1 ? C.white : C.navy, bold: true, align: "center" });
  addText(`workflow-step-${number}-title`, 3.17, y - 0.03, 12.65, 0.60,
    title, { size: 25, color: C.navy, bold: true });
  addText(`workflow-step-${number}-detail`, 3.17, y + 0.60, 12.65, 1.00,
    detail, { size: 19, color: C.ink, valign: "top" });
}
addText("path-regular", 3.18, 34.35, 3.68, 0.56, "Regular  E + I",
  { size: 18, color: C.navy, bold: true });
addText("path-explore", 7.15, 34.35, 3.55, 0.56, "Explore  I",
  { size: 18, color: "#6348A8", bold: true });
addText("path-experience-only", 10.95, 34.35, 4.20, 0.56, "Experience only  E",
  { size: 18, color: "#A86A00", bold: true });
addText("workflow-consent-note", 0.78, 43.20, 15.23, 0.74,
  "Declining consent stops that model step. The application never sends an email.",
  { size: 18, color: C.muted });

sectionHeading(17.00, 22.20, "03", "MATCHING COMPUTATION", 15.45);
addText("matching-summary", 17.02, 23.15, 15.25, 0.70,
  "One active question at a time. Similarities use the same local vector provider.",
  { size: 20, color: C.muted });

const matchSession = node("matching-session", "ellipse", 18.46, 24.22, 2.56, 2.56,
  "Session", "confirmed CV", { stroke: C.cyan, fill: C.cyanPale, dark: false, titleSize: 19, detailSize: 16 });
const matchFaculty = node("matching-faculty", "ellipse", 27.02, 24.22, 2.56, 2.56,
  "Faculty", "approved chunks", { stroke: C.amber, fill: C.amberPale, dark: false, titleSize: 19, detailSize: 15 });
const gate = addShape("matching-candidate-gate", "diamond", 23.34, 28.03, 3.56, 3.56,
  C.white, C.navy, 4);
addText("matching-gate-title", 23.70, 29.20, 2.84, 0.75, "Candidate gate",
  { size: 22, color: C.navy, bold: true, align: "center" });
addText("matching-student-gate-note", 17.35, 28.65, 5.38, 1.56,
  "Only explicit student topic exclusions apply. Invalid session state returns an error.",
  { size: 17, color: C.muted, valign: "top" });
addText("matching-faculty-gate-note", 27.45, 28.65, 5.00, 1.56,
  "Require approved review, quote permission, and at least one valid research chunk.",
  { size: 17, color: C.muted, valign: "top" });
const vectors = node("matching-vectors", "ellipse", 23.64, 31.97, 2.96, 2.96,
  "Vectors", "256-d local cosine", { stroke: C.navy, fill: C.white, dark: false, titleSize: 23, detailSize: 15 });
const experience = node("matching-experience", "ellipse", 19.12, 35.42, 3.12, 3.12,
  "E", "max experience", { stroke: C.cyan, fill: C.cyanPale, dark: false, titleSize: 38, detailSize: 15 });
const intent = node("matching-intent", "ellipse", 28.05, 35.42, 3.12, 3.12,
  "I", "max question", { stroke: C.purple, fill: C.purplePale, dark: false, titleSize: 38, detailSize: 15 });
const score = node("matching-score", "ellipse", 23.25, 38.74, 3.73, 3.73,
  "S", "ranking only", { stroke: C.navy, fill: C.navy, dark: true, titleSize: 44, detailSize: 16 });

arrow("session-to-gate", matchSession, gate, C.cyan, "bottom", "left");
arrow("faculty-to-gate", matchFaculty, gate, C.amber, "bottom", "right");
arrow("gate-to-vectors", gate, vectors, C.navy, "bottom", "top");
arrow("vectors-to-experience", vectors, experience, C.cyan, "bottom", "top");
arrow("vectors-to-intent", vectors, intent, C.purple, "bottom", "top");
arrow("experience-to-score", experience, score, C.cyan, "right", "left");
arrow("intent-to-score", intent, score, C.purple, "left", "right");

addText("experience-max-definition", 17.15, 39.05, 5.70, 1.18,
  "E(p) = max r(e,c) across selected experiences and faculty chunks",
  { size: 16, color: C.ink, valign: "top" });
addText("intent-max-definition", 27.25, 39.05, 5.25, 1.18,
  "I(p) = max r(q,c) across the active question and faculty chunks",
  { size: 16, color: C.ink, valign: "top" });

addText("formula-regular", 17.35, 42.45, 5.17, 0.42,
  "Regular   S = 0.7E + 0.3I", { size: 16, color: C.navy, bold: true, align: "center" });
addText("formula-explore", 22.80, 42.45, 3.82, 0.42,
  "Explore   S = I", { size: 16, color: "#6348A8", bold: true, align: "center" });
addText("formula-experience-only", 26.90, 42.45, 5.35, 0.42,
  "Experience only   S = E", { size: 16, color: "#A86A00", bold: true, align: "center" });
addText("matching-score-note", 17.10, 42.96, 15.40, 0.76,
  "r = (1 + cosine) / 2. Sort by S, then URL and name. Recruitment status stays separate. Scores are not admission odds.",
  { size: 16, color: C.muted, align: "center" });

addText("source-line", 0.70, 44.54, 31.73, 0.42,
  "Source: ResearchFit matching report, checked against working-tree code on 7 Dec 2026.",
  { size: 14, color: C.muted, align: "center" });

const preview = await presentation.export({ slide, format: "png", scale: 0.5 });
await fs.writeFile(PREVIEW, new Uint8Array(await preview.arrayBuffer()));
const pptx = await PresentationFile.exportPptx(presentation);
await pptx.save(DRAFT);
const sizeEmu = `${Math.round(slide.frame.width * 9525)},${Math.round(slide.frame.height * 9525)}`;
console.log(JSON.stringify({
  draft: DRAFT,
  preview: PREVIEW,
  slideFramePx: slide.frame,
  expectedSlideSizeEmu: sizeEmu,
  elements: slide.elements.items.length,
}));
