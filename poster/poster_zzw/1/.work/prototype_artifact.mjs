import fs from "node:fs/promises";
import { FileBlob, PresentationFile } from "@oai/artifact-tool";

const dir = "C:/Users/Collins/Python/FTEC5660/FTEC5660-group_project/poster/poster_zzw/1";
const presentation = await PresentationFile.importPptx(
  await FileBlob.load(`${dir}/template 1.pptx`),
);
const originalSlide = presentation.slides.getItem(0);
const layoutId = originalSlide.layout.id;
originalSlide.delete();
const slide = presentation.slides.add({ layoutId });
slide.frame = { left: 0, top: 0, width: 3178.58, height: 4493.86 };

const layout = presentation.layouts.items.find((item) => item.name === "Title Slide");
const footer = layout.shapes.items.find((shape) => shape.name === "TextBox 32");
footer.text = "FTEC5660 Group Project     ResearchFit";
footer.text.style = { typeface: "Calibri", fontSize: "20pt", bold: true, color: "#1C2935", alignment: "center", verticalAlignment: "middle" };

const title = slide.shapes.add({
  geometry: "textbox",
  name: "poster-title",
  position: { left: 690, top: 54, width: 2400, height: 280 },
  fill: "none",
  line: { style: "solid", fill: "none", width: 0 },
});
title.text = "ResearchFit: Matching Logic\nand Application Architecture";
title.text.style = { typeface: "Calibri", fontSize: "66pt", bold: true, color: "#FFFFFF", alignment: "center", verticalAlignment: "middle" };

const preview = await presentation.export({ slide, format: "png", scale: 0.5 });
await fs.writeFile(`${dir}/.work/prototype_artifact.png`, new Uint8Array(await preview.arrayBuffer()));
const pptx = await PresentationFile.exportPptx(presentation);
await pptx.save(`${dir}/.work/prototype_artifact.pptx`);
console.log("FRAME", JSON.stringify(slide.frame));
