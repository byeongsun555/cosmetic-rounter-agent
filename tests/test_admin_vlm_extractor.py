"""Admin VLM Extractor 단위 테스트 (GPU/VLM 불필요)"""

from core.admin_vlm_extractor import _parse_single_output, _merge_parsed_outputs


class TestParseSingleOutput:
    def test_parse_complete_output(self):
        raw = (
            "**Product Name:** Test Serum\n"
            "**Brand:** TestBrand\n"
            "**Category:** 세럼\n"
            "**Ingredients:** Niacinamide, Hyaluronic Acid, Retinol\n"
            "**Description:** A great serum for skin"
        )
        result = _parse_single_output(raw)
        assert result["product_name"] == "Test Serum"
        assert result["brand"] == "TestBrand"
        assert result["category"] == "세럼"
        assert result["ingredients"] == ["Niacinamide", "Hyaluronic Acid", "Retinol"]
        assert result["description"] == "A great serum for skin"

    def test_parse_unknown_fields(self):
        raw = (
            "**Product Name:** UNKNOWN\n"
            "**Brand:** UNKNOWN\n"
            "**Category:** UNKNOWN\n"
            "**Ingredients:** UNKNOWN\n"
            "**Description:** UNKNOWN"
        )
        result = _parse_single_output(raw)
        assert result["product_name"] == ""
        assert result["brand"] == ""
        assert result["ingredients"] == []

    def test_parse_partial_output(self):
        raw = "**Product Name:** Moisturizer\n**Ingredients:** Water, Glycerin"
        result = _parse_single_output(raw)
        assert result["product_name"] == "Moisturizer"
        assert result["brand"] == ""
        assert len(result["ingredients"]) == 2

    def test_parse_empty_input(self):
        result = _parse_single_output("")
        assert result["product_name"] == ""
        assert result["ingredients"] == []

    def test_ingredients_list_parsed_correctly(self):
        raw = "**Ingredients:** Alpha Arbutin, Beta Glucan, Centella Asiatica"
        result = _parse_single_output(raw)
        assert len(result["ingredients"]) == 3
        assert "Alpha Arbutin" in result["ingredients"]


class TestMergeParsedOutputs:
    def test_merge_takes_first_nonempty(self):
        outputs = [
            {"product_name": "", "brand": "B1", "category": "", "ingredients": ["A"], "description": ""},
            {"product_name": "P2", "brand": "B2", "category": "세럼", "ingredients": ["B"], "description": "D2"},
        ]
        result = _merge_parsed_outputs(outputs, ["raw1", "raw2"])
        assert result["product_name"] == "P2"
        assert result["brand"] == "B1"
        assert result["category"] == "세럼"

    def test_merge_combines_ingredients(self):
        outputs = [
            {"product_name": "", "brand": "", "category": "", "ingredients": ["Niacinamide", "Water"], "description": ""},
            {"product_name": "", "brand": "", "category": "", "ingredients": ["Glycerin", "Retinol"], "description": ""},
        ]
        result = _merge_parsed_outputs(outputs, ["r1", "r2"])
        assert len(result["ingredients"]) == 4
