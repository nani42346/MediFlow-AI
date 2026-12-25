"""Load policy Markdown files and split them into searchable chunks with metadata."""
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from langchain_community.document_loaders import TextLoader

from app.services.policy_service import META_FIELDS, parse_policy_file, policy_files, version_key


def load_policy_chunks() -> list[Document]:
    by_section = MarkdownHeaderTextSplitter([("#", "title"), ("##", "section")], strip_headers=True)
    by_size = RecursiveCharacterTextSplitter(chunk_size=700, chunk_overlap=80)
    chunks = []
    for path in policy_files():
        source = TextLoader(str(path), encoding="utf-8").load()[0].metadata["source"]
        meta, body = parse_policy_file(path)
        base = {f: str(meta[f]) for f in META_FIELDS} | {"source": source, "policy_version_id": version_key(meta["policy_id"], meta["version"])}
        for doc in by_size.split_documents(by_section.split_text(body)):
            section = doc.metadata.get("section", "Overview")
            # The policy name is repeated in each chunk so short sections still match by topic.
            chunks.append(Document(page_content=f"{meta['policy_name']} - {section}\n{doc.page_content}", metadata=base | {"section": section}))
    return chunks
