// Speichert und lädt Checkbox-Status im LocalStorage
function saveCheckboxState(id, checked) {
  localStorage.setItem('checkbox_' + id, checked ? '1' : '0');
}

function loadCheckboxState(id) {
  return localStorage.getItem('checkbox_' + id) === '1';
}

document.addEventListener('DOMContentLoaded', function() {
  document.querySelectorAll('.player-checkbox').forEach(function(checkbox) {
    const pid = checkbox.dataset.playerid;
    checkbox.checked = loadCheckboxState(pid);
    checkbox.addEventListener('change', function() {
      saveCheckboxState(pid, checkbox.checked);
    });
  });
});
