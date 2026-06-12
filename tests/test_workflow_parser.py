from app.workflow_parser import parse_required_models


def test_parse_api_prompt_rules_and_generic_detection():
    workflow = {
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": "dream_model.safetensors"},
        },
        "5": {
            "class_type": "CustomNode",
            "inputs": {"path": "custom/adapter.gguf"},
        },
    }

    models = parse_required_models(
        workflow,
        rules={"CheckpointLoaderSimple": [{"input": "ckpt_name", "type": "checkpoint"}]},
    )

    by_name = {model.name: model for model in models}
    assert by_name["dream_model.safetensors"].model_type == "checkpoint"
    assert by_name["dream_model.safetensors"].confidence == "rule"
    assert by_name["custom/adapter.gguf"].model_type == "unknown"


def test_parse_ui_graph_generic_widget_values():
    workflow = {
        "nodes": [
            {
                "id": 1,
                "type": "UnknownUiNode",
                "widgets_values": ["foo", "models/thing.onnx"],
            }
        ]
    }

    models = parse_required_models(workflow, rules={})

    assert len(models) == 1
    assert models[0].name == "models/thing.onnx"
    assert models[0].status == "unknown_type"
