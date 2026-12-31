// Wrong on purpose: a name that breaks the C# naming conventions. The finding comes from C#'s built-in default
// styles, which apply with or without a rules file, so it is the same without one. What the template
// csharp_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can
// change them, and in a project of several language families it writes the csharp family's rules into
// .headrace/rules.csharp.yaml.
namespace Shop;

public class Receipt
{
    public string printTotal(Cart cart) => $"Total: {cart.Total()}";
}
