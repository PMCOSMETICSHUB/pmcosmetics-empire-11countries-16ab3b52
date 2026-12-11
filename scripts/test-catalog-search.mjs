import assert from "node:assert/strict";
import { matchesCatalogProduct, normalizeCatalogSearchText } from "../public/catalog-search.mjs";

const product = {
  product: "Vitamin C Serum",
  nameAr: "إِسْكِين سيروم فيتامين سي",
  brand: "La Roche-Posay",
  category: "العناية بالبشرة",
  description: "Brightening face serum",
  sku: "PM-SERUM-001",
  ingredients: ["Niacinamide", "Ascorbic Acid"]
};

assert.equal(normalizeCatalogSearchText("إِسْكِين ـ ى"), "اسكين ي");
assert.equal(matchesCatalogProduct(product, "vitamin c"), true);
assert.equal(matchesCatalogProduct(product, "LA ROCHE"), true);
assert.equal(matchesCatalogProduct(product, "pm-serum-001"), true);
assert.equal(matchesCatalogProduct(product, "إسكين سيروم"), true);
assert.equal(matchesCatalogProduct(product, "العناية بالبشرة"), true);
assert.equal(matchesCatalogProduct(product, "niacinamide"), true);
assert.equal(matchesCatalogProduct(product, "ascorbic acid"), true);
assert.equal(matchesCatalogProduct(product, "vitamin unrelated"), false);
assert.equal(matchesCatalogProduct(product, ""), true);
assert.equal(matchesCatalogProduct(null, "anything"), false);

console.log("Catalog search normalization and field matching tests passed");
