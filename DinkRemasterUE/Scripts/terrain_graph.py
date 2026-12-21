"""Named inputs and checked links for the Unreal terrain material builders."""
import unreal


def expressions(mat):
    edit = unreal.MaterialEditingLibrary

    def node(cls, x, y, **props):
        result = edit.create_material_expression(mat, cls, x, y)
        for key, value in props.items():
            result.set_editor_property(key, value)
        return result


    def connect(a, channel, b, pin):
        if not edit.connect_material_expressions(a, channel, b, pin):
            raise RuntimeError('Cannot wire ' + pin)


    def shader(x, y, description, code, output, **sources):
        pins = []
        for key in sources:
            pin = unreal.CustomInput()
            pin.set_editor_property('input_name', key)
            pins.append(pin)
        result = node(unreal.MaterialExpressionCustom, x, y, description=description, code=code,
                      output_type=output, inputs=pins)
        for key, (a, channel) in sources.items():
            connect(a, channel, result, key)
        return result

    return node, connect, shader
