# Extraction contract

Return an envelope with `receipt` and `review_flags`. A receipt has `currency`, an ordered `items` array and the printed final `total`. Each item has `name`, `quantity`, `unit_price` and `line_total`. Keep one entry per purchased row, including duplicate names. Mark unreadable fields with JSON null. For a partial row, preserve the fields the source supports.

Use "VND" when the document or the user's context establishes đồng. Use null and a flag when the currency is uncertain. Scope the money fields to whole VND amounts. A receipt explicitly denominated in another currency needs a user-requested schema for that currency.

| Printed text | Interpretation |
| --- | --- |
| Tên hàng, mặt hàng | Item name. Join wrapped text only when it belongs to the same printed row. |
| SL, số lượng | Quantity. A weight such as 0,5 kg can mean 0.5 units. |
| Đơn giá, ĐG | Price per unit in VND. A grouped amount such as 18.500 is 18500 when consistent with the surrounding VND prices. |
| Thành tiền, TT in an item column | Printed line total. Keep a conflicting value and flag it. |
| Tạm tính, cộng tiền hàng | Subtotal before any tax, discount or final adjustment. |
| Tổng cộng, phải thanh toán, tổng tiền | Final payable total. Inspect nearby labels when several amounts are present. |
| Tiền khách đưa, tiền thừa, tiền trả lại | Cash received or change returned. |

Record each legible adjustment in the review flags. Use the exact wording `Printed discount: 3000 VND`, `Printed tax: 500 VND` or `Printed fee: 1000 VND` for the receipt-level amount of each type. The validator applies these signed adjustments when comparing the item sum with the payable total. Describe any rounding or uncertain adjustment in words. Leave missing printed amounts null even when other numbers suggest a value.

Example for a cropped row:

```json
{
  "receipt": {
    "currency": "VND",
    "items": [
      {"name": "Trà sen", "quantity": 2, "unit_price": null, "line_total": 50000}
    ],
    "total": 50000
  },
  "review_flags": ["Item 1: unreadable unit_price"]
}
```

The local draft helper supports receipts where an item ends in quantity, unit price and line total. On a different layout, use the printed headers and review the image. The validator checks types and arithmetic. It cannot see the original pixels.
