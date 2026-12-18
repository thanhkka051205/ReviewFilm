export function isProductInCategory(product, categoryId) {
  const category = Number(categoryId);
  const productCategory = Number(product.categoryId);
  const name = (product.name || "").toLowerCase();

  if (category === 1) {
    return (
      productCategory === 1 ||
      productCategory === 6 ||
      productCategory === 7 ||
      name.includes("tivi") ||
      name.includes("tv")
    );
  }
  if (category === 2) {
    return (
      (productCategory === 2 ||
        productCategory === 8 ||
        productCategory === 9 ||
        name.includes("điều hòa") ||
        name.includes("máy lạnh")) &&
      !name.includes("quạt") &&
      !name.includes("hơi nước")
    );
  }
  if (category === 3) {
    return (
      productCategory === 3 ||
      productCategory === 10 ||
      productCategory === 11 ||
      productCategory === 12 ||
      name.includes("tủ lạnh")
    );
  }
  if (category === 4) {
    return (
      productCategory === 4 ||
      productCategory === 13 ||
      productCategory === 14 ||
      productCategory === 15 ||
      name.includes("quạt")
    );
  }
  if (category === 5) {
    return (
      productCategory === 5 ||
      productCategory === 16 ||
      productCategory === 17 ||
      productCategory === 18 ||
      name.includes("nồi cơm")
    );
  }
  return productCategory === category;
}
