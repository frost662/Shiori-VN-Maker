"""An exported game keeps its saves in a saves folder next to the exe."""
import vnmaker.player as player_module
from vnmaker.editor.document import Document
from vnmaker.pak import pack_folder, run_packed


def test_run_packed_hands_the_save_folder_to_the_player(tmp_path, monkeypatch):
    story = tmp_path / "story"
    Document.create_new(story, "Saves", "1.0").save()
    game = tmp_path / "game"
    pack_folder(story, game)
    seen = {}

    def fake_run(project_path, save_dir=None):
        seen["project"] = project_path
        seen["saves"] = save_dir
        return 0

    monkeypatch.setattr(player_module, "run", fake_run)
    saves = tmp_path / "exe folder" / "saves"
    assert run_packed(game, saves) == 0
    assert seen["saves"] == saves
    assert seen["project"].name == "story.vnproj"
