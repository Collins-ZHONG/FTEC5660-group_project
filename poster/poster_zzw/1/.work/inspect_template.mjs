import fs from "node:fs/promises";
import { FileBlob, PresentationFile } from "@oai/artifact-tool";

const dir = "C:/Users/Collins/Python/FTEC5660/FTEC5660-group_project/poster/poster_zzw/1";
const source = `${dir}/template 1.pptx`;
const presentation = await PresentationFile.importPptx(await FileBlob.load(source));
console.log("FRAME", JSON.stringify(presentation.slides.getItem(0).frame));
const layout = presentation.layouts.items.find((item) => item.name === "Title Slide");
console.log("LAYOUT", JSON.stringify({ name: layout?.name, id: layout?.id, shapeCount: layout?.shapes.items.length }));
for (const [index, shape] of (layout?.shapes.items ?? []).entries()) {
  console.log("LAYOUT_SHAPE", index, JSON.stringify({
    id: shape.id,
    name: shape.name,
    geometry: shape.geometry,
    position: shape.position,
    text: String(shape.text ?? ""),
    fill: shape.fill,
    line: shape.line,
  }));
}
const result = await presentation.inspect({
  select: "$.slides[*]",
  include: ["id", "index", "layout", "elements.id", "elements.name", "elements.kind", "elements.text", "elements.position", "elements.geometry", "elements.style"],
});
console.log(JSON.stringify(result.records, null, 2));
const png = await presentation.export({ slide: presentation.slides.getItem(0), format: "png", scale: 0.5 });
await fs.writeFile(`${dir}/.work/template-artifact-preview.png`, new Uint8Array(await png.arrayBuffer()));
