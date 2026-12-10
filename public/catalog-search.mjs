export function normalizeCatalogSearchText(value) {
  return String(value ?? "")
    .normalize("NFKC")
    .toLocaleLowerCase("en")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

const SEARCHABLE_FIELDS = [
  "product", "name", "nameAr", "name_ar",
  "brand", "category", "category_id", "subcategory",
  "description", "descriptionAr", "description_ar",
  "sku", "ingredients", "ingredientsAr", "ingredients_ar",
  "inci", "inciName", "inci_name"
];

export function matchesCatalogProduct(product, query) {
  const tokens = normalizeCatalogSearchText(query).split(" ").filter(Boolean);
  if (tokens.length === 0) return true;

  const searchableValues = SEARCHABLE_FIELDS.flatMap((field) => {
    const value = product?.[field];
    return Array.isArray(value) ? value : [value];
  }).filter((value) => value !== undefined && value !== null && value !== "");

  const haystack = normalizeCatalogSearchText(searchableValues.join(" "));
  return tokens.every((token) => haystack.includes(token));
}
