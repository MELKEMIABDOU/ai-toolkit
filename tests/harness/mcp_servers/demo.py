"""Petit serveur MCP de test : 2 outils, aucune dépendance réseau."""

from mcp.server import MCPServer

server = MCPServer("demo")


@server.tool()
def echo(text: str) -> str:
    """Renvoie le texte reçu."""
    return f"echo: {text}"


@server.tool()
def fail(reason: str) -> str:
    """Échoue toujours."""
    raise ValueError(reason)


if __name__ == "__main__":
    server.run()
