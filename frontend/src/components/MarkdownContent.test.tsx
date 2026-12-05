import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { MarkdownContent } from "./MarkdownContent";

describe("MarkdownContent", () => {
  it("renders headings, emphasis, and lists as formatted content", () => {
    const markup = renderToStaticMarkup(createElement(MarkdownContent, {
      content: "# Test heading\n\n**Important**\n\n- First step",
    }));

    expect(markup).toContain("<h1>Test heading</h1>");
    expect(markup).toContain("<strong>Important</strong>");
    expect(markup).toContain("<li>First step</li>");
  });
});
