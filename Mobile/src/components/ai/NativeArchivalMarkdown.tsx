import { Fragment } from "react";
import { Linking, ScrollView, StyleSheet, Text, View } from "react-native";
import {
  parseMarkdownBlocks,
  type MarkdownInlineSpan,
} from "@/lib/markdown-helpers";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONT_FAMILIES,
  ARCHIVAL_RADII,
  ARCHIVAL_SPACING,
} from "@/theme/archival";

export interface NativeArchivalMarkdownProps {
  content: string;
}

function renderInlineSpans(spans: readonly MarkdownInlineSpan[], baseStyle: object) {
  return spans.map((span, idx) => {
    if (span.kind === "bold") {
      return (
        <Text key={idx} style={[baseStyle, styles.bold]}>
          {span.text}
        </Text>
      );
    }
    if (span.kind === "italic") {
      return (
        <Text key={idx} style={[baseStyle, styles.italic]}>
          {span.text}
        </Text>
      );
    }
    if (span.kind === "code") {
      return (
        <Text key={idx} style={styles.inlineCode}>
          {` ${span.text} `}
        </Text>
      );
    }
    if (span.kind === "link") {
      return (
        <Text
          key={idx}
          style={[baseStyle, styles.link]}
          onPress={() => {
            void Linking.openURL(span.href).catch(() => {});
          }}
        >
          {span.text}
        </Text>
      );
    }
    return <Fragment key={idx}>{span.text}</Fragment>;
  });
}

export function NativeArchivalMarkdown({ content }: NativeArchivalMarkdownProps) {
  const blocks = parseMarkdownBlocks(content);
  if (blocks.length === 0) {
    return null;
  }

  return (
    <View style={styles.container}>
      {blocks.map((block, idx) => {
        if (block.kind === "heading") {
          const headingStyle =
            block.level === 1
              ? styles.h1
              : block.level === 2
                ? styles.h2
                : block.level === 3
                  ? styles.h3
                  : styles.h4;
          return (
            <View
              key={idx}
              style={[
                styles.headingWrap,
                block.level <= 2 && styles.headingUnderlined,
              ]}
            >
              <Text style={headingStyle}>
                {renderInlineSpans(block.spans, headingStyle)}
              </Text>
            </View>
          );
        }

        if (block.kind === "divider") {
          return <View key={idx} style={styles.divider} />;
        }

        if (block.kind === "blockquote") {
          return (
            <View key={idx} style={styles.blockquote}>
              <Text style={styles.paragraph}>
                {renderInlineSpans(block.spans, styles.paragraph)}
              </Text>
            </View>
          );
        }

        if (block.kind === "codeBlock") {
          return (
            <ScrollView
              key={idx}
              horizontal
              showsHorizontalScrollIndicator={false}
              style={styles.codeBlock}
            >
              <Text style={styles.codeBlockText}>{block.text}</Text>
            </ScrollView>
          );
        }

        if (block.kind === "bulletList") {
          return (
            <View key={idx} style={styles.list}>
              {block.items.map((itemSpans, itemIdx) => (
                <View key={itemIdx} style={styles.listRow}>
                  <Text style={styles.bulletMarker}>•</Text>
                  <Text style={styles.listItemText}>
                    {renderInlineSpans(itemSpans, styles.listItemText)}
                  </Text>
                </View>
              ))}
            </View>
          );
        }

        if (block.kind === "orderedList") {
          return (
            <View key={idx} style={styles.list}>
              {block.items.map((item, itemIdx) => (
                <View key={itemIdx} style={styles.listRow}>
                  <Text style={styles.orderedMarker}>{item.marker}</Text>
                  <Text style={styles.listItemText}>
                    {renderInlineSpans(item.spans, styles.listItemText)}
                  </Text>
                </View>
              ))}
            </View>
          );
        }

        if (block.kind === "table") {
          return (
            <ScrollView
              key={idx}
              horizontal
              showsHorizontalScrollIndicator
              style={styles.tableScroll}
            >
              <View style={styles.tableBox}>
                <View style={styles.tableHeaderRow}>
                  {block.headers.map((cellSpans, cIdx) => (
                    <View
                      key={cIdx}
                      style={[
                        styles.tableCell,
                        cIdx > 0 && styles.tableCellLeftBorder,
                      ]}
                    >
                      <Text style={styles.tableHeaderText}>
                        {renderInlineSpans(cellSpans, styles.tableHeaderText)}
                      </Text>
                    </View>
                  ))}
                </View>
                {block.rows.map((rowCells, rIdx) => (
                  <View key={rIdx} style={styles.tableBodyRow}>
                    {rowCells.map((cellSpans, cIdx) => (
                      <View
                        key={cIdx}
                        style={[
                          styles.tableCell,
                          cIdx > 0 && styles.tableCellLeftBorder,
                        ]}
                      >
                        <Text style={styles.tableCellText}>
                          {renderInlineSpans(cellSpans, styles.tableCellText)}
                        </Text>
                      </View>
                    ))}
                  </View>
                ))}
              </View>
            </ScrollView>
          );
        }

        return (
          <Text key={idx} style={styles.paragraph}>
            {renderInlineSpans(block.spans, styles.paragraph)}
          </Text>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: ARCHIVAL_SPACING.xs,
  },
  headingWrap: {
    marginTop: 4,
  },
  headingUnderlined: {
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
    paddingBottom: 3,
  },
  h1: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 17,
    lineHeight: 23,
    color: ARCHIVAL_COLORS.ink,
  },
  h2: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 15.5,
    lineHeight: 21,
    color: ARCHIVAL_COLORS.ink,
  },
  h3: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 14.5,
    lineHeight: 20,
    color: ARCHIVAL_COLORS.crimson,
  },
  h4: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.serifSemiBold,
    fontSize: 13.5,
    lineHeight: 19,
    color: ARCHIVAL_COLORS.ink,
  },
  paragraph: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13.5,
    lineHeight: 20,
    color: ARCHIVAL_COLORS.ink,
  },
  bold: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansSemiBold,
    color: ARCHIVAL_COLORS.ink,
  },
  italic: {
    fontStyle: "italic",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  inlineCode: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    color: ARCHIVAL_COLORS.crimson,
  },
  link: {
    color: ARCHIVAL_COLORS.crimson,
    textDecorationLine: "underline",
  },
  divider: {
    height: 1,
    backgroundColor: ARCHIVAL_COLORS.border,
    marginVertical: 4,
  },
  blockquote: {
    borderLeftWidth: 2,
    borderLeftColor: ARCHIVAL_COLORS.gold,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderTopRightRadius: ARCHIVAL_RADII.sm,
    borderBottomRightRadius: ARCHIVAL_RADII.sm,
    paddingHorizontal: ARCHIVAL_SPACING.sm,
    paddingVertical: ARCHIVAL_SPACING.xs,
  },
  codeBlock: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.parchment,
    padding: ARCHIVAL_SPACING.sm,
  },
  codeBlockText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoRegular,
    fontSize: 11.5,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.ink,
  },
  list: {
    gap: 4,
    paddingLeft: 2,
  },
  listRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 6,
  },
  bulletMarker: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 13,
    lineHeight: 20,
    color: ARCHIVAL_COLORS.gold,
  },
  orderedMarker: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 12.5,
    lineHeight: 20,
    color: ARCHIVAL_COLORS.crimson,
    minWidth: 18,
  },
  listItemText: {
    flex: 1,
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 13.5,
    lineHeight: 20,
    color: ARCHIVAL_COLORS.ink,
  },
  tableScroll: {
    marginVertical: 2,
  },
  tableBox: {
    borderWidth: 1,
    borderColor: ARCHIVAL_COLORS.border,
    borderRadius: ARCHIVAL_RADII.sm,
    backgroundColor: ARCHIVAL_COLORS.surface,
    overflow: "hidden",
  },
  tableHeaderRow: {
    flexDirection: "row",
    backgroundColor: ARCHIVAL_COLORS.parchment,
    borderBottomWidth: 1,
    borderBottomColor: ARCHIVAL_COLORS.border,
  },
  tableBodyRow: {
    flexDirection: "row",
    borderTopWidth: 1,
    borderTopColor: ARCHIVAL_COLORS.border,
  },
  tableCell: {
    width: 120,
    paddingHorizontal: ARCHIVAL_SPACING.xs,
    paddingVertical: 6,
  },
  tableCellLeftBorder: {
    borderLeftWidth: 1,
    borderLeftColor: ARCHIVAL_COLORS.border,
  },
  tableHeaderText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.monoMedium,
    fontSize: 11,
    textTransform: "uppercase",
    color: ARCHIVAL_COLORS.inkMuted,
  },
  tableCellText: {
    fontFamily: ARCHIVAL_FONT_FAMILIES.sansRegular,
    fontSize: 12,
    lineHeight: 17,
    color: ARCHIVAL_COLORS.ink,
  },
});
